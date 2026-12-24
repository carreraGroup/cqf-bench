"""Loss-minimizing normalization for common FHIR execution results."""
from __future__ import annotations

from typing import Any


def normalize_parameters(document: dict[str, Any]) -> dict[str, Any]:
    values = []
    for parameter in document.get("parameter", []) or []:
        if not isinstance(parameter, dict):
            continue
        value = {k: v for k, v in parameter.items() if k.startswith("value")}
        entry = {"name": parameter.get("name"), "values": value}
        if "resource" in parameter:
            entry["resource"] = parameter["resource"]
        if "part" in parameter:
            entry["parts"] = parameter["part"]
        values.append(entry)
    return {"resource_type": document.get("resourceType", "Parameters"), "parameters": values}


def normalize_measure_report(document: dict[str, Any]) -> dict[str, Any]:
    """Preserve group, population, count, code and stratifier identities."""
    groups = []
    for group in document.get("group", []) or []:
        if not isinstance(group, dict):
            continue
        populations = []
        for population in group.get("population", []) or []:
            code = population.get("code") or {}
            populations.append({
                "id": population.get("id"),
                "codes": [coding for coding in code.get("coding", []) or []],
                "count": population.get("count"),
                "extensions": population.get("extension", []),
            })
        groups.append({
            "id": group.get("id"),
            "populations": populations,
            "stratifier": group.get("stratifier", []),
        })
    return {
        "resource_type": document.get("resourceType", "MeasureReport"),
        "status": document.get("status"),
        "type": document.get("type"),
        "measure": document.get("measure"),
        "period": document.get("period"),
        "groups": groups,
    }
