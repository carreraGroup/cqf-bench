"""Capability discovery and honest scenario applicability checks."""
from __future__ import annotations

import json
from typing import Any

from .loading import EngineConfig, _http


def discover(cfg: EngineConfig, timeout: float = 30.0) -> dict[str, Any]:
    """Discover FHIR capabilities, or use explicit hints for native adapters."""
    if cfg.adapter.startswith("native"):
        return {"transport": "native", "status": "HINTED",
                "capabilities": sorted(set(cfg.capability_hints)), "raw": None}
    url = cfg.base_url + cfg.fhir_base_path + "/metadata"
    try:
        status, _headers, body = _http("GET", url, headers=cfg.headers, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return {"transport": "fhir-rest", "status": "ERROR", "url": url,
                "capabilities": sorted(set(cfg.capability_hints)), "error": str(exc)}
    capabilities = set(cfg.capability_hints)
    document = None
    if 200 <= status < 300:
        try:
            document = json.loads(body or b"{}")
        except (TypeError, ValueError):
            document = None
        if isinstance(document, dict):
            if str(document.get("fhirVersion", "")).startswith("4"):
                capabilities.add("fhir-r4")
            for rest in document.get("rest", []) or []:
                for resource in rest.get("resource", []) or []:
                    rtype = resource.get("type")
                    if rtype:
                        capabilities.add(f"resource:{rtype}")
                    for interaction in resource.get("interaction", []) or []:
                        code = interaction.get("code")
                        if rtype and code:
                            capabilities.add(f"interaction:{rtype}:{code}")
                    for operation in resource.get("operation", []) or []:
                        definition = str(operation.get("definition", ""))
                        code = operation.get("name") or definition.rsplit("/", 1)[-1]
                        if code:
                            capabilities.add(f"operation:{code}")
    return {"transport": "fhir-rest", "status": "OK" if 200 <= status < 300 else "ERROR",
            "http_status": status, "url": url, "capabilities": sorted(capabilities),
            "raw": document}


def missing(required: list[str], discovered: dict[str, Any] | None) -> list[str]:
    """Return missing requirements only when discovery was successful/hinted."""
    if not discovered or discovered.get("status") not in ("OK", "HINTED"):
        return []
    supported = set(discovered.get("capabilities", []))
    return [cap for cap in required if cap not in supported]
