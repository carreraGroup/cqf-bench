"""Adapter lifecycle tests: preparation is not verification."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from cqf_bench.loading import (
    BulkNdjsonStreamAdapter,
    BundleRestAdapter,
    EngineConfig,
    load_engines,
)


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


def _engines_yaml(tmp_path: Path) -> Path:
    path = tmp_path / "engines.yaml"
    path.write_text("engines:\n"
                    "- {name: a, base_url: 'http://a', headers: {Authorization: 'Bearer ${T_A}'}}\n"
                    "- {name: b, base_url: 'http://b', headers: {Authorization: 'Bearer ${T_B}'}}\n")
    return path


def test_header_variables_are_expanded_for_selected_engines_only(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("T_A", "secret")
    monkeypatch.delenv("T_B", raising=False)
    engine, = load_engines(_engines_yaml(tmp_path), ["a"])
    assert engine.headers == {"Authorization": "Bearer secret"}
    with pytest.raises(SystemExit, match="T_B is not set"):
        load_engines(_engines_yaml(tmp_path), ["b"])


@pytest.mark.parametrize("poll, message", [
    ((404, {}, b"{}"), "HTTP 404"),
    ((200, {}, b'{"status": "cancelled"}'), "cancelled"),
    ((200, {}, b'{"status": "running"}'), "still 'running'"),
])
def test_lost_ingest_job_fails_instead_of_hanging(monkeypatch, tmp_path: Path, poll, message):
    def fake_http(method, url, *, body=None, headers, timeout):
        return (202, {}, b'{"jobId": "j1"}') if method == "POST" else poll

    monkeypatch.setattr("cqf_bench.loading._http", fake_http)
    cfg = EngineConfig(name="m", base_url="http://stub", load={"job_timeout_seconds": 0})
    adapter = BulkNdjsonStreamAdapter(cfg, line_source=lambda: iter([("Patient", "{}")]))
    with pytest.raises(RuntimeError, match=message):
        adapter.load(tmp_path, {}, lambda *_: None)
