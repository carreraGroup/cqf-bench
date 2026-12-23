"""Clinical artifact identity and corruption checks."""
from __future__ import annotations

import json

import pytest

from cqf_bench import artifacts, querycatalog


def test_catalog_writes_and_validates_artifact_manifest(tmp_path):
    result = querycatalog.write_query_catalog(tmp_path)
    manifest = artifacts.validate(tmp_path)
    assert result["artifact_set_id"] == manifest["artifact_set_id"]
    assert len(manifest["files"]) == 11  # one Library, one ValueSet, nine Measures


def test_modified_artifact_is_rejected(tmp_path):
    querycatalog.write_query_catalog(tmp_path)
    path = tmp_path / "libraries" / "BenchSynthea.json"
    doc = json.loads(path.read_text())
    doc["version"] = "changed"
    path.write_text(json.dumps(doc))
    with pytest.raises(artifacts.ArtifactError, match="hash mismatch"):
        artifacts.validate(tmp_path)
