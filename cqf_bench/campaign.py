"""Engine-neutral campaign evidence and comparison."""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path
from typing import Any

from .status import PASS


def environment_fingerprint() -> dict[str, Any]:
    return {
        "platform": platform.platform(),
        "system": platform.system(),
        "machine": platform.machine(),
        "python": sys.version,
        "processor": platform.processor(),
    }


def _records(engine_result: dict) -> list[dict]:
    """One record per scenario, taking its worst trial so that no failure is hidden."""
    trials = engine_result.get("trials") or [{"scenarios": engine_result.get("scenarios", [])}]
    worst: dict[str, dict] = {}
    for trial in trials:
        for record in trial.get("scenarios", []):
            sid = record["id"]
            if sid not in worst or (worst[sid].get("status") == PASS
                                    and record.get("status") != PASS):
                worst[sid] = record
    return list(worst.values())


def _comparability_gaps(plan: dict, results: dict) -> list[str]:
    """Reasons these results cannot be compared as the plan describes."""
    reasons = []
    protocol = plan.get("protocol", {})
    executed = results.get("executed") or {}
    if not plan.get("dataset_id"):
        reasons.append("plan has no dataset identity")
    if not plan.get("artifact_set_id"):
        reasons.append("plan has no artifact-set identity")
    if not protocol.get("cache_state"):
        reasons.append("cache state is undisclosed")
    if results.get("plan_id") != plan.get("plan_id"):
        reasons.append("results belong to a different plan")
    for key, label in (("dataset_id", "dataset"), ("artifact_set_id", "artifact set")):
        if plan.get(key) and executed.get(key) != plan[key]:
            reasons.append(f"executed {label} does not match the plan")
    if executed.get("max_patients") is not None:
        reasons.append("run was capped to fewer patients than the dataset")
    if executed.get("timeout_seconds") != protocol.get("timeout_seconds"):
        reasons.append("executed timeout does not match the plan")
    expected_mode = {"patient": "per-patient", "population": "measure"}.get(plan.get("workload"))
    if expected_mode and executed.get("mode") not in (None, expected_mode):
        reasons.append("executed mode does not match the plan")
    ran = {e["engine"]: e for e in results.get("engines", [])}
    if set(ran) != set(plan.get("engines", [])):
        reasons.append("engines run do not match the plan")
    repetitions = protocol.get("repetitions", 1)
    if any(len(e.get("trials") or [None]) != repetitions for e in ran.values()):
        reasons.append("trial count does not match the plan")
    return reasons


def compare(plan: dict, results: dict, *, profile: dict | None = None,
            hardware_label: str | None = None) -> dict[str, Any]:
    engines = results.get("engines", [])
    scenario_ids = [s["id"] for s in plan.get("scenarios", [])]
    records = {e["engine"]: {r["id"]: r for r in _records(e)} for e in engines}
    matrix = []
    for sid in scenario_ids:
        cells = {}
        for name, by_id in records.items():
            record = by_id.get(sid)
            cells[name] = None if record is None else {
                "status": record.get("status"),
                "passed": record.get("passed"),
                "expected_population": record.get("expected_population"),
                "engine_population": record.get("engine_population"),
                "normalized": record.get("normalized"),
            }
        matrix.append({"id": sid, "engines": cells})

    reasons = _comparability_gaps(plan, results)
    comparable = not reasons
    coverage = {}
    for engine_result in engines:
        rows = list(records[engine_result["engine"]].values())
        all_passed = len(rows) == len(scenario_ids) > 0 and all(r.get("status") == PASS for r in rows)
        coverage[engine_result["engine"]] = {
            "total": len(rows),
            "pass": sum(r.get("status") == PASS for r in rows),
            "unsupported": sum(r.get("status") == "UNSUPPORTED" for r in rows),
            "error": sum(r.get("status") in {"ERROR", "TIMEOUT", "INVALID"} for r in rows),
            # Correctness-gated: skipped or failed work would make an engine look fast.
            "timing": engine_result.get("timing") if all_passed else None,
        }
    return {
        "schema_version": "cqf-bench-campaign-v1",
        "plan_id": plan.get("plan_id"),
        "dataset_id": plan.get("dataset_id"),
        "artifact_set_id": plan.get("artifact_set_id"),
        "profile": profile,
        "hardware_label": hardware_label,
        "environment": environment_fingerprint(),
        "comparable": comparable,
        "noncomparable_reasons": reasons,
        "coverage": coverage,
        "scenario_matrix": matrix,
    }


def write(path: Path, campaign: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(campaign, indent=2) + "\n")
