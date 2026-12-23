"""Execution surfaces for standards-based FHIR and native engine clients."""
from __future__ import annotations

import json
import time
import urllib.parse
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from .loading import EngineConfig, _http
from .normalization import normalize_measure_report, normalize_parameters


class NativeClient(Protocol):
    def evaluate_patient(self, library: str, expression: str, patient_id: str) -> Any: ...
    def evaluate_population(self, measure: str, parameters: dict[str, Any]) -> Any: ...


def _extract_value(document: dict, expression: str):
    values = []
    nested = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("name") == expression:
                values.extend(v for k, v in node.items() if k.startswith("value"))
                if "resource" in node:
                    values.append(node["resource"])
                if isinstance(node.get("part"), list):
                    nested.extend(node["part"])
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(document)
    if nested:
        return nested
    if len(values) == 1:
        return values[0]
    return values or None


def _measure_population(document: dict) -> Any:
    for group in document.get("group", []) or []:
        for population in group.get("population", []) or []:
            codes = [c.get("code") for c in (population.get("code") or {}).get("coding", [])]
            if "initial-population" in codes:
                return population.get("count")
    return None


@dataclass
class FhirExecutionAdapter:
    cfg: EngineConfig
    timeout: float = 60.0
    http: Callable = _http

    def evaluate_patient(self, library: str, expression: str, patient_id: str):
        query = urllib.parse.urlencode({"subject": f"Patient/{patient_id}", "expression": expression})
        url = f"{self.cfg.base_url}{self.cfg.cqf_base_path}/Library/{library}/$evaluate?{query}"
        started = time.perf_counter()
        status, _headers, body = self.http("GET", url, headers=self.cfg.headers, timeout=self.timeout)
        elapsed = (time.perf_counter() - started) * 1000.0
        document = None
        value = None
        normalized = None
        if 200 <= status < 300 and body:
            try:
                document = json.loads(body)
                value = _extract_value(document, expression)
                normalized = normalize_parameters(document)
            except (TypeError, ValueError):
                pass
        return status, value, elapsed, normalized

    def evaluate_population(self, measure: str, parameters: dict[str, Any]):
        query = urllib.parse.urlencode(parameters)
        body = json.dumps({"resourceType": "Parameters", "parameter": [
            {"name": "periodStart", "valueDate": parameters["periodStart"]},
            {"name": "periodEnd", "valueDate": parameters["periodEnd"]},
            {"name": "reportType", "valueString": parameters["reportType"]},
        ]}).encode()
        url = f"{self.cfg.base_url}{self.cfg.cqf_base_path}/Measure/{measure}/$evaluate-measure?{query}"
        started = time.perf_counter()
        status, _headers, body = self.http(
            "POST", url, body=body,
            headers={"Content-Type": "application/fhir+json", **self.cfg.headers},
            timeout=self.timeout,
        )
        elapsed = (time.perf_counter() - started) * 1000.0
        document = None
        count = None
        normalized = None
        if 200 <= status < 300 and body:
            try:
                document = json.loads(body)
                count = _measure_population(document)
                normalized = normalize_measure_report(document)
            except (TypeError, ValueError):
                pass
        return status, count, elapsed, normalized


@dataclass
class NativeExecutionAdapter:
    """Native surface; no REST URL or FHIR HTTP contract is implied."""
    client: NativeClient | None

    def evaluate_patient(self, library: str, expression: str, patient_id: str):
        if self.client is None:
            return 501, None, 0.0, None
        started = time.perf_counter()
        value = self.client.evaluate_patient(library, expression, patient_id)
        return 200, value, (time.perf_counter() - started) * 1000.0, {"native": value}

    def evaluate_population(self, measure: str, parameters: dict[str, Any]):
        if self.client is None:
            return 501, None, 0.0, None
        started = time.perf_counter()
        value = self.client.evaluate_population(measure, parameters)
        return 200, value, (time.perf_counter() - started) * 1000.0, {"native": value}


def make_execution_adapter(cfg: EngineConfig, timeout: float = 60.0, *,
                           native_client: NativeClient | None = None,
                           http: Callable = _http):
    if cfg.adapter.startswith("native"):
        return NativeExecutionAdapter(native_client)
    return FhirExecutionAdapter(cfg, timeout, http)
