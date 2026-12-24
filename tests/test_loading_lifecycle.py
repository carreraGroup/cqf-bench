"""Adapter lifecycle tests: preparation is not verification."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from cqf_bench.loading import BundleRestAdapter, EngineConfig


def _canonical_hash(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def test_bundle_adapter_requires_counts_and_content_for_verified_target(monkeypatch, tmp_path: Path):
    patient = {"resourceType": "Patient", "id": "p1", "active": True}
    patient_hash = _canonical_hash(patient)
    calls = []

    def fake_http(method, url, *, body=None, headers, timeout):
        calls.append((method, url))
        if "?_summary=count" in url:
            rtype = url.rsplit("/", 1)[-1].split("?", 1)[0]
            total = {"Patient": 1, "Observation": 2}[rtype]
            return 200, {}, json.dumps({"resourceType": "Bundle", "total": total}).encode()
        if url.endswith("/Patient/p1"):
            stored = {**patient, "meta": {"versionId": "1", "lastUpdated": "2026-01-01T00:00:00Z"}}
            return 200, {}, json.dumps(stored).encode()
        return 404, {}, b"{}"

    monkeypatch.setattr("cqf_bench.loading._http", fake_http)
    cfg = EngineConfig(
        name="fake", base_url="http://stub", fhir_base_path="/fhir",
        validation={"mode": "fhir-counts+content",
                    "checks": [{"path": "Patient/p1", "sha256": patient_hash}]},
    )
    adapter = BundleRestAdapter(cfg)
    result = adapter.validate(tmp_path, {"by_type": {"Patient": 1, "Observation": 2}})
    assert result["verified"] is True
    assert result["level"] == "counts-and-content"
    assert len(calls) == 3


def test_bundle_adapter_rejects_count_only_validation(monkeypatch, tmp_path: Path):
    def fake_http(method, url, *, body=None, headers, timeout):
        return 200, {}, json.dumps({"resourceType": "Bundle", "total": 1}).encode()

    monkeypatch.setattr("cqf_bench.loading._http", fake_http)
    cfg = EngineConfig(
        name="fake", base_url="http://stub",
        validation={"mode": "fhir-counts+content", "checks": []},
    )
    result = BundleRestAdapter(cfg).validate(
        tmp_path, {"by_type": {"Patient": 1}},
    )
    assert result["verified"] is False
    assert result["reason"] == "count or content mismatch"
