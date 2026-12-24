"""CONF — CQF / Clinical Reasoning **REST endpoint conformance** probes.

Orthogonal to CQL capability and correctness (the Q## queries): CONF answers "does this engine
*expose* the CQF operations at all?" — you cannot benchmark a framework you can't reach. Each
probe issues one request (`GET /metadata`, `POST /Library/$evaluate`, `Measure/$evaluate-measure`,
`$care-gaps`, `$collect-data`, `PlanDefinition/$apply`, …) and classifies the HTTP status into
success / unsupported / warning / fail. `UNSUPPORTED` (a clean decline) counts as a pass — the
finding is informative, not a defect.

Scenarios are folder-based YAML under ``bench/scenarios/tpcqf/CONF*/`` (method, path, optional
query/payload, and an ``expected_http`` status→bucket map). Results carry ``conformance`` +
``http_status`` so :mod:`cqf_bench.reporting` renders them alongside the query results.
"""
from __future__ import annotations

import glob
import json
import urllib.parse
from pathlib import Path

import yaml

from .loading import REQUEST_FAILURES, EngineConfig, _http, describe_failure
from .status import conformance_status


def load_conf_scenarios(suite_dir: Path) -> list[dict]:
    scenarios = []
    for path in sorted(glob.glob(str(Path(suite_dir) / "CONF*" / "scenario.yaml"))):
        scenarios.append(yaml.safe_load(Path(path).read_text()))
    return scenarios


def classify_conf(status: int, expected: dict) -> str:
    for bucket in ("success", "unsupported", "warning", "fail"):
        if status in (expected.get(bucket) or []):
            return bucket
    return "unexpected"


def _sub_pid(value, patient_id: str):
    """Substitute ``{patient_id}`` in a string, or in every string of a payload."""
    if isinstance(value, str):
        return value.replace("{patient_id}", patient_id)
    if isinstance(value, dict):
        return {k: _sub_pid(v, patient_id) for k, v in value.items()}
    if isinstance(value, list):
        return [_sub_pid(v, patient_id) for v in value]
    return value


class ConfRunner:
    def __init__(self, cfg: EngineConfig, suite_dir: Path, *, patient_id: str = "p1",
                 timeout: float = 30.0, scenario_ids: set[str] | None = None):
        self.cfg = cfg
        self.patient_id = patient_id
        self.timeout = timeout
        self.scenarios = [s for s in load_conf_scenarios(suite_dir)
                          if scenario_ids is None or s.get("id") in scenario_ids]

    def run_one(self, conf: dict, progress=None) -> dict:
        base = self.cfg.base_url + self.cfg.cqf_base_path
        path = _sub_pid(conf.get("path", ""), self.patient_id)
        url = base + path
        query = {k: _sub_pid(str(v), self.patient_id) for k, v in (conf.get("query") or {}).items()}
        if query:
            url += "?" + urllib.parse.urlencode(query)
        payload = _sub_pid(conf.get("payload"), self.patient_id)
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/fhir+json", **self.cfg.headers} if body else self.cfg.headers
        try:
            status, _, _ = _http(conf.get("method", "GET").upper(), url, body=body,
                                 headers=headers, timeout=self.timeout)
        except REQUEST_FAILURES as exc:
            failure, message = describe_failure(exc)
            if progress:
                progress(1, conf["id"])
            return {"id": conf["id"], "name": conf.get("name"), "http_status": None,
                    "conformance": "fail", "status": failure, "passed": False,
                    "errors": [message]}
        bucket = classify_conf(status, conf.get("expected_http") or {})
        if progress:
            progress(1, conf["id"])
        return {
            "id": conf["id"], "name": conf.get("name"), "http_status": status,
            "conformance": bucket, "status": conformance_status(bucket),
            "passed": bucket in ("success", "unsupported"),
        }

    def run_all(self, progress=None) -> list[dict]:
        return [self.run_one(c, progress) for c in self.scenarios]
