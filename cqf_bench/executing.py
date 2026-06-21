"""Execute library — run the scenario suite against engines and time/validate it.

Engines are plain `base_url`s (local or remote; no Docker). Each engine runs its
whole selected suite before the next starts — execute MEASURES latency, so
engines must not contend. A scenario passes only if the engine returns the exact
expected answer (per the catalog's per-archetype expected) AND responds OK;
latency is recorded alongside.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import yaml

from cqf_bench.corpus import archetype_for
from cqf_bench.loading import EngineConfig, _http  # reuse config + HTTP helper

ProgressCb = Callable[[int, str], None]


# ---- selection --------------------------------------------------------------
def select_scenarios(scenarios: list[dict], selectors: list[str]) -> list[dict]:
    """Filter scenarios by friendly keywords / family / id (union)."""
    if not selectors or "all" in selectors:
        return list(scenarios)
    sel = {s.lower() for s in selectors}
    out = []
    for sc in scenarios:
        sid = sc["id"]
        delivery = sc["delivery"]
        family = sc["family"]
        match = (
            "cap" in sel
            or ("preload" in sel and delivery == "P")
            or ("inline" in sel and delivery == "I")
            or family.lower() in sel
            or sid.lower() in sel
        )
        if match:
            out.append(sc)
    return out


def archetype_of(patient_index: int, scale: int, mix) -> str:
    """Archetype for patient pN (1-based), from scale + population mix."""
    return archetype_for((patient_index - 1) / scale, tuple(mix))


# ---- conformance (CONF) scenarios -------------------------------------------
def load_conf_scenarios(suite_dir: Path) -> list[dict]:
    """Load folder-based CONF conformance scenarios (id, method, path, expected_http)."""
    out = []
    for d in sorted(suite_dir.glob("CONF*")):
        f = d / "scenario.yaml"
        if f.is_file():
            out.append(yaml.safe_load(f.read_text()))
    return out


def select_conf(confs: list[dict], selectors: list[str]) -> list[dict]:
    if not selectors or "all" in selectors:
        return list(confs)
    sel = {s.lower() for s in selectors}
    return [c for c in confs if "conf" in sel or c["id"].lower() in sel]


def classify_conf(status: int, expected: dict) -> str:
    for bucket in ("success", "unsupported", "warning", "fail"):
        if status in (expected.get(bucket) or []):
            return bucket
    return "unexpected"


def _sub_pid(obj, pid: str = "p1"):
    if isinstance(obj, str):
        return obj.replace("{patient_id}", pid)
    if isinstance(obj, dict):
        return {k: _sub_pid(v, pid) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sub_pid(x, pid) for x in obj]
    return obj


# ---- result extraction ------------------------------------------------------
def extract_value(params: dict, expression: str):
    """Pull the scalar / boolean / list result for `expression` out of a Parameters.

    Scalars come back as a value*; list results come back as a node whose nested
    `part[]` entries each carry a value* (returned as a Python list).
    """
    scalars: list = []  # value* on nodes named `expression`
    nested: list = []   # nested part[] items on a node named `expression` (Mercury lists)

    def walk(node):
        if isinstance(node, dict):
            if node.get("name") == expression:
                for k, v in node.items():
                    if k.startswith("value"):
                        scalars.append(v)
                if "resource" in node:          # list item returned as a resource
                    scalars.append(node["resource"])
                if isinstance(node.get("part"), list):
                    nested.extend(node["part"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for it in node:
                walk(it)

    walk(params)
    if nested:                       # Mercury list: one node, nested items
        return nested
    if len(scalars) == 1:            # scalar
        return scalars[0]
    if len(scalars) > 1:             # HAPI list: repeated same-named params
        return scalars
    return None


# ---- engine adapter ---------------------------------------------------------
@dataclass
class ExecResult:
    engine: str
    scenarios: list = field(default_factory=list)


class EngineExecutor:
    def __init__(self, cfg: EngineConfig, manifest: dict, corpus_dir: Path,
                 timeout: float = 60.0, max_patients: int | None = None):
        self.cfg = cfg
        self.manifest = manifest
        self.corpus = corpus_dir
        self.timeout = timeout
        self.scale = manifest["scale"]
        self.mix = manifest["population_mix"]
        self.n = min(self.scale, max_patients) if max_patients else self.scale

    # -- preload libraries + valuesets (idempotent PUT-by-id) --
    def preload(self) -> None:
        fhir = self.cfg.base_url + self.cfg.fhir_base_path
        for sub in ("libraries", "valuesets"):
            d = self.corpus / sub
            if not d.is_dir():
                continue
            rtype = "Library" if sub == "libraries" else "ValueSet"
            for f in sorted(d.glob("*.json")):
                res = json.loads(f.read_text())
                hdrs = {"Content-Type": "application/fhir+json", **self.cfg.headers}
                # NOTE: engines cache the compiled library by id+version, so changing
                # CQL without bumping the version requires a fresh engine to recompile.
                _http("PUT", f"{fhir}/{rtype}/{res['id']}",
                      body=json.dumps(res).encode(), headers=hdrs, timeout=self.timeout)

    # -- one $evaluate request, timed --
    def _evaluate(self, scenario: dict, patient: str) -> tuple[int, object, float]:
        cqf = self.cfg.base_url + self.cfg.cqf_base_path
        lib = scenario["library"]
        expr = scenario["expression"]
        t0 = time.perf_counter()
        if scenario["delivery"] == "P":
            qs = urllib.parse.urlencode({"subject": f"Patient/{patient}", "expression": expr})
            status, _, resp = _http("GET", f"{cqf}/Library/{lib}/$evaluate?{qs}",
                                    headers=self.cfg.headers, timeout=self.timeout)
        else:
            body = self._inline_body(scenario, patient, expr)
            hdrs = {"Content-Type": "application/fhir+json", **self.cfg.headers}
            status, _, resp = _http("POST", f"{cqf}/Library/{lib}/$evaluate",
                                    body=body, headers=hdrs, timeout=self.timeout)
        dt = (time.perf_counter() - t0) * 1000.0
        value = None
        if 200 <= status < 300 and resp:
            try:
                value = extract_value(json.loads(resp), expr)
            except Exception:  # noqa: BLE001
                value = None
        return status, value, dt

    def _inline_body(self, scenario: dict, patient: str, expr: str) -> bytes:
        # Assemble Parameters{subject, expression, data=<patient slice>} from the
        # per-archetype inline-data template, stamped with the patient id.
        arch = archetype_of(int(patient[1:]), self.scale, self.mix)
        suffix = "-edge" if scenario.get("inline_include_edge") else ""
        tmpl = (self.corpus / "inline-data" / f"{arch}{suffix}.ndjson").read_text()
        block = tmpl.replace("__PID__", patient)
        entries = [{"resource": json.loads(ln)} for ln in block.splitlines() if ln.strip()]
        params = {"resourceType": "Parameters", "parameter": [
            {"name": "subject", "valueString": f"Patient/{patient}"},
            {"name": "expression", "valueString": expr},
            {"name": "data", "resource": {"resourceType": "Bundle", "type": "collection", "entry": entries}},
        ]}
        return json.dumps(params).encode()

    def _expected_map(self, scenario: dict) -> dict:
        doc = yaml.safe_load((self.corpus / "expected" / f"{scenario['id']}.yaml").read_text())
        return doc["expected_by_archetype"]

    # -- run one scenario over the patient set --
    def run_scenario(self, scenario: dict, progress: ProgressCb) -> dict:
        exp_map = self._expected_map(scenario)
        lat: list[float] = []
        correct = 0
        ok = 0
        errors: list[str] = []
        for i in range(1, self.n + 1):
            pid = f"p{i}"
            status, value, dt = self._evaluate(scenario, pid)
            lat.append(dt)
            if 200 <= status < 300:
                ok += 1
                exp = exp_map[archetype_of(i, self.scale, self.mix)]
                got = len(value) if (scenario["result_type"] == "list" and isinstance(value, list)) else value
                if got == exp:
                    correct += 1
                elif len(errors) < 3:
                    errors.append(f"{pid}: got {got!r} want {exp!r}")
            elif len(errors) < 3:
                errors.append(f"{pid}: HTTP {status}")
            progress(1, scenario["id"])
        lat.sort()
        n = len(lat) or 1
        return {
            "id": scenario["id"], "delivery": scenario["delivery"], "band": scenario["band"],
            "requests": len(lat), "ok": ok, "correct": correct,
            "passed": correct == len(lat) and len(lat) > 0,
            "latency_ms": {
                "p50": lat[int(0.50 * (n - 1))], "p95": lat[int(0.95 * (n - 1))],
                "max": lat[-1], "mean": sum(lat) / n,
            },
            "errors": errors,
        }

    # -- run one conformance probe (single request, classified by status) --
    def run_conf(self, conf: dict, progress: ProgressCb) -> dict:
        method = conf.get("method", "GET")
        path = _sub_pid(conf.get("path", "/"))
        url = self.cfg.base_url + self.cfg.cqf_base_path + path
        if conf.get("query"):
            q = {k: _sub_pid(str(v)) for k, v in conf["query"].items()}
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(q)
        hdrs = dict(self.cfg.headers)
        body = None
        if conf.get("payload") is not None:
            body = json.dumps(_sub_pid(conf["payload"])).encode()
            hdrs["Content-Type"] = "application/fhir+json"
        t0 = time.perf_counter()
        status, _, _ = _http(method, url, body=body, headers=hdrs, timeout=self.timeout)
        dt = (time.perf_counter() - t0) * 1000.0
        bucket = classify_conf(status, conf.get("expected_http", {}))
        progress(1, conf["id"])
        return {
            "id": conf["id"], "type": "conformance", "method": method, "path": conf.get("path"),
            "http_status": status, "conformance": bucket,
            "passed": bucket in ("success", "unsupported"),
            "requests": 1, "latency_ms": {"p50": dt, "p95": dt, "max": dt, "mean": dt},
            "errors": [] if bucket in ("success", "unsupported") else [f"HTTP {status} ({bucket})"],
        }


def total_requests(scenarios: list[dict], n_patients: int) -> int:
    return len(scenarios) * n_patients
