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
    trials = engine_result.get("trials") or []
    if trials:
        return trials[0].get("scenarios", [])
    return engine_result.get("scenarios", [])


def compare(plan: dict, results: dict, *, profile: dict | None = None,
            hardware_label: str | None = None) -> dict[str, Any]:
    engines = results.get("engines", [])
    scenario_ids = [s["id"] for s in plan.get("scenarios", [])]
    by_engine = {e["engine"]: e for e in engines}
    matrix = []
    for sid in scenario_ids:
        cells = {}
        for name, engine_result in by_engine.items():
            record = next((r for r in _records(engine_result) if r.get("id") == sid), None)
            cells[name] = None if record is None else {
                "status": record.get("status"),
                "passed": record.get("passed"),
                "expected_population": record.get("expected_population"),
                "engine_population": record.get("engine_population"),
                "normalized": record.get("normalized"),
            }
        matrix.append({"id": sid, "engines": cells})

    reasons = []
    if not plan.get("dataset_id"):
        reasons.append("plan has no dataset identity")
    if not plan.get("artifact_set_id"):
        reasons.append("plan has no artifact-set identity")
    if not plan.get("protocol", {}).get("cache_state"):
        reasons.append("cache state is undisclosed")
    comparable = not reasons
    coverage = {}
    for name, engine_result in by_engine.items():
        rows = _records(engine_result)
        coverage[name] = {
            "total": len(rows),
            "pass": sum(r.get("status") == PASS for r in rows),
            "unsupported": sum(r.get("status") == "UNSUPPORTED" for r in rows),
            "error": sum(r.get("status") in {"ERROR", "TIMEOUT", "INVALID"} for r in rows),
            "timing": engine_result.get("timing"),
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
