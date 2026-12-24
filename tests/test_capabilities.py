"""Capability discovery and applicability gates."""
from __future__ import annotations

import json

from cqf_bench.capabilities import discover, missing
from cqf_bench.loading import EngineConfig


def test_discover_parses_fhir_capability_statement(monkeypatch):
    document = {"resourceType": "CapabilityStatement", "fhirVersion": "4.0.1",
                "rest": [{"resource": [{"type": "Patient",
                                         "interaction": [{"code": "read"}],
                                         "operation": [{"name": "evaluate"}]}]}]}
    monkeypatch.setattr("cqf_bench.capabilities._http",
                        lambda *args, **kwargs: (200, {}, json.dumps(document).encode()))
    result = discover(EngineConfig(name="fake", base_url="http://stub"))
    assert result["status"] == "OK"
    assert "fhir-r4" in result["capabilities"]
    assert "interaction:Patient:read" in result["capabilities"]
    assert missing(["fhir-r4", "resource:Observation"], result) == ["resource:Observation"]


def test_native_capabilities_use_hints_without_http():
    result = discover(EngineConfig(name="native", base_url="", adapter="native-sdk",
                                   capability_hints=["cql-evaluation"]))
    assert result["status"] == "HINTED"
    assert missing(["cql-evaluation"], result) == []


def test_fhir_discovery_cannot_rule_out_what_it_cannot_express():
    result = {"status": "OK", "capabilities": ["fhir-r4"]}
    assert missing(["fhir-r4", "cql-evaluation", "terminology"], result) == []
    assert missing(["operation:evaluate"], result) == ["operation:evaluate"]


def test_native_hints_are_a_full_declaration():
    result = {"status": "HINTED", "capabilities": ["cql-evaluation"]}
    assert missing(["cql-evaluation", "terminology"], result) == ["terminology"]
