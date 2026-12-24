"""Synthea per-patient execution runner.

Evaluates the Synthea-native query set (:mod:`cqf_bench.querycatalog`) per patient via
``Library/$evaluate`` and checks each answer against the frozen tally oracle
(:mod:`cqf_bench.answerkey`). Correctness is the **differential** step: an engine "passes" a
query only if it agrees with the tally on *every* patient; with ≥2 engines run, agreement
with the tally implies agreement with each other.

Per-patient support is treated as a **capability probe** — an engine that doesn't implement
``Library/$evaluate`` surfaces as ``unsupported`` (an informative finding, not a failure),
reusing the conformance bucket the report already understands.

Reuses `extract_value` / `_latency_stats` (result normalization + correctness-gated latency),
`_http`, and the expander's patient enumeration. Emits a `reporting`-compatible result record.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import expander
from .artifacts import resource_sha256, validate as validate_artifacts, write_install_state
from .loading import REQUEST_FAILURES, EngineConfig, _http, describe_failure
from .normalization import normalize_measure_report, normalize_parameters
from .execution_adapters import make_execution_adapter
from .status import ERROR, FAIL, PASS, TIMEOUT, UNSUPPORTED

# statuses that mean "this engine doesn't offer per-patient Library/$evaluate"
_UNSUPPORTED_STATUS = {404, 405, 501}

# Give up on a query after this many requests in a row get no response, so a hung engine
# costs a few timeouts per query rather than one per patient.
MAX_CONSECUTIVE_FAILURES = 3


def _latency_stats(samples: list[float]) -> dict:
    """p50/p95/max/mean over `samples` (ms); all-None when there are no samples.

    Only correct responses reach this list (correctness-gated timing), so an empty list means
    the engine got nothing right and has no latency to report — hence None rather than 0.
    """
    if not samples:
        return {"p50": None, "p95": None, "max": None, "mean": None}
    s = sorted(samples)
    n = len(s)
    return {"p50": s[int(0.50 * (n - 1))], "p95": s[int(0.95 * (n - 1))],
            "max": s[-1], "mean": sum(s) / n}


def extract_value(params: dict, expression: str):
    """Pull the scalar / boolean / list result for `expression` out of a Parameters.

    Normalizes engine shapes: scalars as value*, HAPI repeated same-named params as a list,
    Mercury nested part[] as a list.
    """
    scalars: list = []
    nested: list = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("name") == expression:
                for k, v in node.items():
                    if k.startswith("value"):
                        scalars.append(v)
                if "resource" in node:
                    scalars.append(node["resource"])
                if isinstance(node.get("part"), list):
                    nested.extend(node["part"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for it in node:
                walk(it)

    walk(params)
    if nested:
        return nested
    if len(scalars) == 1:
        return scalars[0]
    if len(scalars) > 1:
        return scalars
    return None


def _qualifies(result_type: str, value: object) -> bool:
    if result_type == "boolean":
        return bool(value)
    return isinstance(value, (int, float)) and value > 0


def _coerce(result_type: str, value: object) -> object:
    """Normalize an engine value to compare against the tally (bool / int)."""
    if result_type == "boolean":
        if isinstance(value, str):
            return value.strip().lower() == "true"
        return bool(value)
    # count
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, str) and value.lstrip("-").isdigit():
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    return value


class SyntheaExecutor:
    def __init__(self, cfg: EngineConfig, pool_dir: Path, pool_manifest: dict,
                 catalog_dir: Path, answer_key: dict, *, scale: int, seed: int = 0,
                 timeout: float = 60.0, max_patients: int | None = None,
                 artifact_state: Path | None = None,
                 scenario_ids: set[str] | None = None):
        self.cfg = cfg
        self.pool_dir = Path(pool_dir)
        self.pool_manifest = pool_manifest
        self.catalog_dir = Path(catalog_dir)
        self.answer_key = answer_key
        self.seed = seed
        self.timeout = timeout
        self.artifact_state = Path(artifact_state) if artifact_state else None
        self.execution_adapter = make_execution_adapter(
            cfg, timeout, http=lambda *args, **kwargs: _http(*args, **kwargs)
        )
        self.k, self.max_patients = expander.resolve_tiles(pool_manifest["scale"], scale=scale)
        if max_patients is not None:
            self.max_patients = min(self.max_patients or max_patients, max_patients)
        self.binding = [q for q in json.loads((self.catalog_dir / "querycatalog.json").read_text())["queries"]
                        if scenario_ids is None or q.get("id") in scenario_ids]
        self.artifact_manifest = validate_artifacts(self.catalog_dir)
        self._patient_ids: list[tuple[str, str]] | None = None
        self._prepare_failure: Exception | None = None
        self._prepared = False

    # -- patient enumeration (same tiled ids the loader created) --
    def _patients(self) -> list[tuple[str, str]]:
        # Listing ids decompresses the whole pool, so do it once rather than per query.
        if self._patient_ids is None:
            self._patient_ids = list(expander.iter_expanded_patient_ids(
                self.pool_dir, self.pool_manifest, self.k, self.seed, self.max_patients))
        return self._patient_ids

    def _n_patients(self) -> int:
        base = self.pool_manifest["scale"]
        full = self.k * base
        return min(full, self.max_patients) if self.max_patients is not None else full

    # -- engine calls --
    def reset_cache(self) -> bool:
        """Best-effort: reset the engine's compiled CQL artifact caches (libraries/measures/
        valuesets) so a run starts clean without bumping resource versions. Returns True if the
        engine supports it (POST {cqf}/$clear-cache); harmless no-op otherwise."""
        cqf = self.cfg.base_url + self.cfg.cqf_base_path
        try:
            status, _, _ = _http("POST", f"{cqf}/$clear-cache", body=None,
                                 headers=self.cfg.headers, timeout=self.timeout)
            return 200 <= status < 300
        except Exception:  # noqa: BLE001
            return False

    def preload(self) -> dict:
        if self.cfg.adapter.startswith("native"):
            return {
                "artifact_set_id": self.artifact_manifest["artifact_set_id"],
                "mode": "native-delegated", "installed": 0, "reused": 0,
                "records": [],
            }
        fhir = self.cfg.base_url + self.cfg.fhir_base_path
        records = []
        for sub in ("valuesets", "libraries", "measures"):
            for path in sorted((self.catalog_dir / sub).glob("*.json")):
                res = json.loads(path.read_text())
                url = f"{fhir}/{res['resourceType']}/{res['id']}"
                entry = next(
                    item for item in self.artifact_manifest["files"]
                    if item["path"] == path.relative_to(self.catalog_dir).as_posix()
                )
                action = "installed"
                status = None
                if self.artifact_state is not None:
                    # The server is authoritative. Local state only tells us
                    # where to write evidence; a GET content match is required
                    # before skipping the PUT.
                    status, _, body = _http(
                        "GET", url, headers=self.cfg.headers, timeout=self.timeout,
                    )
                    actual = None
                    if 200 <= status < 300:
                        try:
                            actual = resource_sha256(json.loads(body))
                        except (AttributeError, TypeError, ValueError):
                            actual = None
                    if actual == entry.get("canonical_sha256"):
                        action = "reused"
                    else:
                        status, _, _ = _http(
                            "PUT", url, body=path.read_bytes(),
                            headers={"Content-Type": "application/fhir+json", **self.cfg.headers},
                            timeout=self.timeout,
                        )
                else:
                    status, _, _ = _http(
                        "PUT", url, body=path.read_bytes(),
                        headers={"Content-Type": "application/fhir+json", **self.cfg.headers},
                        timeout=self.timeout,
                    )
                if action == "installed" and not 200 <= (status or 0) < 300:
                    raise RuntimeError(f"artifact install HTTP {status}: {url}")
                records.append({"path": entry["path"], "resource": f"{res['resourceType']}/{res['id']}",
                                "action": action, "status": status})
        evidence = {
            "artifact_set_id": self.artifact_manifest["artifact_set_id"],
            "installed": sum(r["action"] == "installed" for r in records),
            "reused": sum(r["action"] == "reused" for r in records),
            "records": records,
        }
        if self.artifact_state is not None:
            write_install_state(
                self.artifact_state, engine=self.cfg.name, engine_version=self.cfg.version,
                artifact_manifest=self.artifact_manifest, records=records,
            )
        return evidence

    def _expected_population(self, qid: str) -> int:
        """Ground-truth # qualifying patients over the loaded set (tally, composes K×)."""
        q = self.answer_key["queries"][qid]
        exp_map, rtype = q["per_patient"], q["result_type"]
        return sum(1 for _tiled, base in self._patients() if _qualifies(rtype, exp_map.get(base)))

    def _evaluate(self, library: str, expr: str, tiled_id: str):
        return self.execution_adapter.evaluate_patient(library, expr, tiled_id)

    # -- run one query over all patients --
    def run_query(self, q: dict, progress=None) -> dict:
        qid, lib, expr, rtype = q["id"], q["library"], q["expression"], q["result_type"]
        exp_map = self.answer_key["queries"][qid]["per_patient"]
        pool_pop = self.answer_key["queries"][qid]["population_count"]

        timed: list[float] = []
        correct = ok = requests = engine_pop = expected_pop = 0
        errors: list[str] = []
        probed = aborted = timed_out = False
        unanswered = 0  # consecutive requests with no response
        for tiled_id, base_id in self._patients():
            # ground-truth expected for this patient (from the tally, via its pool source)
            exp = exp_map.get(base_id)
            if _qualifies(rtype, exp):
                expected_pop += 1  # accumulates to k · pool_pop over full tiles (composability)

            if aborted:
                continue  # keep counting the expected population over the full cohort
            try:
                status, value, dt, _normalized = self._evaluate(lib, expr, tiled_id)
            except REQUEST_FAILURES as exc:
                failure, message = describe_failure(exc)
                timed_out = timed_out or failure == TIMEOUT
                requests += 1
                unanswered += 1
                if len(errors) < 3:
                    errors.append(f"{tiled_id[:8]}: {message}")
                if progress:
                    progress(1, qid)
                if unanswered >= MAX_CONSECUTIVE_FAILURES:
                    aborted = True
                    errors.append(f"stopped after {unanswered} consecutive requests "
                                  "without a response")
                continue
            unanswered = 0
            if not probed:
                probed = True
                if status in _UNSUPPORTED_STATUS:
                    return {"id": qid, "conformance": "unsupported", "http_status": status,
                            "status": UNSUPPORTED, "passed": False, "description": q["description"]}
            requests += 1
            if 200 <= status < 300:
                ok += 1
                if value is None:  # no answer in the response; never read it as false
                    if len(errors) < 3:
                        errors.append(f"{tiled_id[:8]}: response has no value for {expr}")
                    if progress:
                        progress(1, qid)
                    continue
                got = _coerce(rtype, value)
                if _qualifies(rtype, got):
                    engine_pop += 1
                if got == exp:
                    correct += 1
                    timed.append(dt)
                elif len(errors) < 3:
                    errors.append(f"{tiled_id[:8]}: got {got!r} want {exp!r}")
            elif len(errors) < 3:
                errors.append(f"{tiled_id[:8]}: HTTP {status}")
            if progress:
                progress(1, qid)
        passed = correct == requests and requests > 0
        if passed:
            result_status = PASS
        elif timed_out:
            result_status = TIMEOUT
        else:
            result_status = ERROR if ok < requests else FAIL
        return {
            "id": qid, "description": q["description"], "result_type": rtype,
            "requests": requests, "ok": ok, "correct": correct, "timed": len(timed),
            "passed": passed, "status": result_status,
            "expected_population": expected_pop, "engine_population": engine_pop,
            "pool_population": pool_pop,  # k=1 base; expected_population = k · pool_population
            "latency_ms": _latency_stats(timed), "errors": errors,
        }

    # -- population measure mode (one whole-cohort $evaluate-measure per query) --
    def run_measure(self, q: dict, progress=None) -> dict:
        qid, mid = q["id"], q["measure"]
        expected = self._expected_population(qid)
        try:
            status, got, dt, normalized = self.execution_adapter.evaluate_population(
                mid, {"periodStart": "2000-01-01", "periodEnd": "2030-12-31",
                      "reportType": "population"}
            )
        except REQUEST_FAILURES as exc:
            if progress:
                progress(1, qid)
            return {**self._no_response(q, exc), "mode": "measure", "requests": 1,
                    "expected_population": expected, "patients": self._n_patients()}
        if progress:
            progress(1, qid)
        if status in _UNSUPPORTED_STATUS:
            return {"id": qid, "mode": "measure", "conformance": "unsupported",
                    "http_status": status, "status": UNSUPPORTED, "passed": False,
                    "description": q["description"]}
        err = None if 200 <= status < 300 else f"HTTP {status}"
        n = self._n_patients()
        correct = got == expected
        return {
            "id": qid, "mode": "measure", "description": q["description"],
            "requests": 1, "ok": 1 if 200 <= status < 300 else 0,
            "correct": 1 if correct else 0, "passed": correct,
            "status": PASS if correct else (ERROR if err else FAIL),
            "expected_population": expected, "engine_population": got, "patients": n,
            "patients_per_second": round(n / (dt / 1000.0)) if correct and dt > 0 else None,
            "latency_ms": _latency_stats([dt] if correct else []),
            "normalized": normalized,
            "errors": [err] if err else [],
        }

    @staticmethod
    def _no_response(q: dict, exc: Exception) -> dict:
        failure, message = describe_failure(exc)
        return {"id": q["id"], "description": q["description"], "requests": 0, "ok": 0,
                "correct": 0, "passed": False, "status": failure,
                "expected_population": None, "engine_population": None,
                "latency_ms": _latency_stats([]), "errors": [message]}

    def prepare(self) -> None:
        """Install artifacts and list patients: setup that must stay out of query timing."""
        if self._prepared:
            return
        self._prepared = True
        self._patients()
        try:
            self.artifact_install_evidence = self.preload()
        except REQUEST_FAILURES as exc:
            self._prepare_failure = exc

    def run_all(self, progress=None, mode: str = "per-patient") -> list[dict]:
        self.prepare()
        if self._prepare_failure is not None:
            # Unreachable engine: record it, so the other engines' results survive.
            return [self._no_response(q, self._prepare_failure) for q in self.binding]
        if mode == "measure":
            return [self.run_measure(q, progress) for q in self.binding]
        return [self.run_query(q, progress) for q in self.binding]


def extract_measure_population(report: dict) -> object:
    """Pull the initial-population count out of a MeasureReport (any engine's shape)."""
    groups = report.get("group", []) or []
    for group in groups:
        for pop in group.get("population", []) or []:
            codes = [c.get("code") for c in (pop.get("code") or {}).get("coding", [])]
            if "initial-population" in codes:
                return pop.get("count")
    # fallback: the first population's count
    for group in groups:
        pops = group.get("population", []) or []
        if pops:
            return pops[0].get("count")
    return None
