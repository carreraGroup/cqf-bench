"""Dataset hardening and measure-pilot package validation."""
from __future__ import annotations

import json

import pytest
import yaml

from cqf_bench.dataset_hardening import validate_pool
from cqf_bench.measure_pilot import MeasurePilotError, validate_package


def test_tiny_style_pool_is_integrity_valid_but_not_formal(mini_pool):
    pool, _manifest = mini_pool
    result = validate_pool(pool)
    assert result["valid"] is True
    formal = validate_pool(pool, formal=True)
    assert formal["valid"] is False
    assert any("immutable" in error for error in formal["errors"])


def test_measure_pilot_validates_dependency_closure(tmp_path):
    package = tmp_path / "package"
    (package / "resources").mkdir(parents=True)
    (package / "manifest.yaml").write_text(yaml.safe_dump({
        "measure_id": "M1", "measure_version": "2025", "model": "FHIR R4",
        "source_revision": "abc123", "license": "Apache-2.0",
        "measurement_period": {"start": "2025-01-01", "end": "2025-12-31"},
        "expected_results": "expected-results.json", "rights_reviewed": True,
    }))
    (package / "resources" / "measure.json").write_text(json.dumps({
        "resourceType": "Measure", "id": "M1", "library": ["http://x/Library/L1"]
    }))
    (package / "resources" / "library.json").write_text(json.dumps({
        "resourceType": "Library", "id": "L1", "url": "http://x/Library/L1"
    }))
    assert validate_package(package)["valid"] is True


def test_measure_pilot_rejects_missing_manifest(tmp_path):
    with pytest.raises(MeasurePilotError, match="missing manifest"):
        validate_package(tmp_path)
