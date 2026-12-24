"""Fixture-backed queries (Q10-Q19) — reproduce published $evaluate-measure counts.

Correctness-only **external conformance anchors**: each fixture is a self-contained transaction
bundle imported byte-for-byte from Blaze's own evaluate-measure integration tests, with an
expected ``first_population_count`` that Blaze asserts. Running them cross-engine shows whether
an engine reproduces Blaze's numbers — a differential against a *reference implementation*, not
just our tally.

Fixtures reuse ids (``Patient/0``, ``Measure/0``, ``Library/0``), so they require
**fresh-engine-state per scenario**. We reset the engine between fixtures (clear compiled CQL
artifacts via ``$clear-cache`` + delete the reused patient ids) and assume the engine holds no
other data — so point this at a *dedicated, empty* engine, not one loaded with a corpus.
"""
from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

import yaml

from .execsynthea import extract_measure_population
from .loading import REQUEST_FAILURES, EngineConfig, _http, describe_failure
from .normalization import normalize_measure_report
from .status import ERROR, FAIL, NOT_RUN, PASS, UNSUPPORTED

# Fixtures reuse Patient/0..4; delete a bit beyond that between fixtures to clear leftovers.
RESET_PATIENT_IDS = 12
_UNSUPPORTED_STATUS = {404, 405, 501}


def load_fixture_suite(suite_dir: Path) -> list[dict]:
    suite_dir = Path(suite_dir)
    scenarios = []
    for d in sorted(suite_dir.glob("Q*")):
        sc_path = d / "scenario.yaml"
        if not sc_path.exists():
            continue
        sc = yaml.safe_load(sc_path.read_text())
        sc["_bundle"] = d / "bundle.json"
        scenarios.append(sc)
    return scenarios


class FixtureResetError(RuntimeError):
    """The engine could not be emptied, so a population count would be meaningless."""


class FixtureRunner:
    def __init__(self, cfg: EngineConfig, suite_dir: Path, timeout: float = 120.0,
                 scenario_ids: set[str] | None = None):
        self.cfg = cfg
        self.timeout = timeout
        self._delete_bundle: bytes | None = None
        self.scenarios = [s for s in load_fixture_suite(suite_dir)
                          if scenario_ids is None or s.get("id") in scenario_ids]

    def _hdrs(self) -> dict:
        return {"Content-Type": "application/fhir+json", **self.cfg.headers}

    def _bulk_api(self) -> bool:
        return self.cfg.load_mode() == "bulk-ndjson"

    def _reset(self) -> None:
        """Fresh-engine-state: clear compiled CQL artifacts + delete reused resources."""
        cqf = self.cfg.base_url + self.cfg.cqf_base_path
        try:
            _http("POST", f"{cqf}/$clear-cache", body=None, headers=self.cfg.headers,
                  timeout=self.timeout)
        except Exception:  # noqa: BLE001
            pass
        if not self._bulk_api():
            self._reset_fhir()
            return
        for i in range(RESET_PATIENT_IDS):
            try:
                _http("DELETE", f"{cqf}/data/{i}", headers=self.cfg.headers, timeout=self.timeout)
            except Exception:  # noqa: BLE001
                pass

    def _reset_fhir(self) -> None:
        """Standard FHIR reset: delete every resource any fixture creates, then check."""
        fhir = self.cfg.base_url + self.cfg.fhir_base_path
        if self._delete_bundle is None:
            urls = {entry["request"]["url"] for sc in self.scenarios
                    for entry in json.loads(Path(sc["_bundle"]).read_bytes())["entry"]}
            # Patients last, after the resources that refer to them.
            ordered = sorted(urls, key=lambda url: (url.startswith("Patient/"), url))
            self._delete_bundle = json.dumps({
                "resourceType": "Bundle", "type": "transaction",
                "entry": [{"request": {"method": "DELETE", "url": url}} for url in ordered],
            }).encode()
        status, _, resp = _http("POST", fhir, body=self._delete_bundle, headers=self._hdrs(),
                                timeout=self.timeout)
        if not 200 <= status < 300:
            raise FixtureResetError(f"reset HTTP {status}: {resp[:150]!r}")
        status, _, resp = _http("GET", f"{fhir}/Patient?_summary=count",
                                headers={"Cache-Control": "no-cache", **self.cfg.headers},
                                timeout=self.timeout)
        remaining = json.loads(resp or b"{}").get("total") if 200 <= status < 300 else None
        if remaining != 0:
            raise FixtureResetError(f"engine is not empty after reset: {remaining} patients")

    def run_fixture(self, sc: dict, progress=None) -> dict:
        cqf = self.cfg.base_url + self.cfg.cqf_base_path
        fid = sc["id"]
        self._reset()

        # setup (outside any timing): load the self-contained bundle
        load_url = (f"{cqf}/data/bundle" if self._bulk_api()
                    else self.cfg.base_url + self.cfg.fhir_base_path)
        status, _, resp = _http("POST", load_url, body=Path(sc["_bundle"]).read_bytes(),
                                headers=self._hdrs(), timeout=self.timeout)
        if not 200 <= status < 300:
            if progress:
                progress(1, fid)
            return {"id": fid, "passed": False, "status": ERROR, "conformance": "fail", "http_status": status,
                    "errors": [f"load bundle HTTP {status}: {resp[:150]!r}"]}

        req = sc.get("request", {})
        path = req.get("path", "/Measure/0/$evaluate-measure")
        q = req.get("query", {}) or {}
        qs = urllib.parse.urlencode(q)
        body = json.dumps({"resourceType": "Parameters", "parameter": [
            {"name": "periodStart", "valueDate": q.get("periodStart", "2000-01-01")},
            {"name": "periodEnd", "valueDate": q.get("periodEnd", "2100-01-01")},
            {"name": "reportType", "valueString": q.get("reportType", "population")},
        ]}).encode()
        status, _, resp = _http("POST", f"{cqf}{path}?{qs}", body=body, headers=self._hdrs(),
                                timeout=self.timeout)
        if progress:
            progress(1, fid)
        if status in _UNSUPPORTED_STATUS:
            return {"id": fid, "conformance": "unsupported", "status": UNSUPPORTED,
                    "http_status": status, "passed": False,
                    "description": sc.get("name")}

        expected = (sc.get("expected") or {}).get("first_population_count")
        got, err, normalized = None, None, None
        if 200 <= status < 300 and resp:
            try:
                document = json.loads(resp)
                got = extract_measure_population(document)
                normalized = normalize_measure_report(document)
            except Exception as e:  # noqa: BLE001
                err = f"parse: {e}"
        else:
            err = f"HTTP {status}: {resp[:150]!r}"
        passed = got == expected
        return {
            "id": fid, "description": sc.get("name"), "features": sc.get("features"),
            "passed": passed, "status": PASS if passed else (ERROR if err else FAIL),
            "expected_population": expected, "engine_population": got,
            "provenance_revision": (sc.get("provenance") or {}).get("revision"),
            "normalized": normalized,
            "errors": [err] if err else [],
        }

    def run_all(self, progress=None) -> list[dict]:
        if self.cfg.isolation != "dedicated-fixture":
            return [{
                "id": sc["id"], "description": sc.get("name"), "status": NOT_RUN,
                "passed": False,
                "reason": "fixture suite requires engine isolation=dedicated-fixture",
            } for sc in self.scenarios]
        return [self._run_guarded(sc, progress) for sc in self.scenarios]

    def _run_guarded(self, sc: dict, progress=None) -> dict:
        """Record a fixture whose request got no response, then let the suite continue."""
        try:
            return self.run_fixture(sc, progress)
        except (FixtureResetError, *REQUEST_FAILURES) as exc:
            failure, message = ((ERROR, str(exc)) if isinstance(exc, FixtureResetError)
                                else describe_failure(exc))
            if progress:
                progress(1, sc["id"])
            return {"id": sc["id"], "description": sc.get("name"), "passed": False,
                    "status": failure, "conformance": "fail", "http_status": None,
                    "expected_population": (sc.get("expected") or {}).get("first_population_count"),
                    "engine_population": None, "errors": [message]}
