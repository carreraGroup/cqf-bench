"""M1 dataset-cache invariants over the small synthetic test pool."""
from __future__ import annotations

import json

import pytest

from cqf_bench.lifecycle import (
    DatasetCacheError,
    materialize_cached,
    record_prepared_target,
    validate_dataset,
    validate_prepared_target,
)


def test_materialize_cached_reuses_verified_dataset(mini_pool, tmp_path):
    pool, manifest = mini_pool
    first = materialize_cached(pool, manifest, scale=5, seed=7, cache_dir=tmp_path)
    assert first.cache_hit is False
    assert first.manifest["requested_scale"] == 5
    assert first.manifest["scale"] == 5
    assert len(json.loads((first.path / "patients.json").read_text())["patients"]) == 5

    second = materialize_cached(pool, manifest, scale=5, seed=7, cache_dir=tmp_path)
    assert second.cache_hit is True
    assert second.path == first.path
    assert second.manifest["dataset_id"] == first.manifest["dataset_id"]


def test_changed_seed_gets_distinct_dataset(mini_pool, tmp_path):
    pool, manifest = mini_pool
    a = materialize_cached(pool, manifest, scale=5, seed=1, cache_dir=tmp_path)
    b = materialize_cached(pool, manifest, scale=5, seed=2, cache_dir=tmp_path)
    assert a.path != b.path
    assert a.manifest["dataset_id"] != b.manifest["dataset_id"]


def test_corrupt_cache_is_refused(mini_pool, tmp_path):
    pool, manifest = mini_pool
    artifact = materialize_cached(pool, manifest, scale=5, cache_dir=tmp_path)
    data = artifact.path / artifact.manifest["data"]["file"]
    data.write_bytes(data.read_bytes() + b"corrupt")
    with pytest.raises(DatasetCacheError, match="hash mismatch"):
        materialize_cached(pool, manifest, scale=5, cache_dir=tmp_path)
    with pytest.raises(DatasetCacheError):
        validate_dataset(artifact.path)


def test_incomplete_cache_is_refused(mini_pool, tmp_path):
    pool, manifest = mini_pool
    artifact = materialize_cached(pool, manifest, scale=5, cache_dir=tmp_path)
    (artifact.path / ".complete").unlink()
    with pytest.raises(DatasetCacheError, match="incomplete"):
        materialize_cached(pool, manifest, scale=5, cache_dir=tmp_path)


def test_prepared_target_requires_matching_identity_and_verification(mini_pool, tmp_path):
    pool, manifest = mini_pool
    dataset = materialize_cached(pool, manifest, scale=5, cache_dir=tmp_path / "datasets")
    target_dir = tmp_path / "targets" / "engine-a"
    args = {
        "dataset": dataset.manifest,
        "engine": "engine-a",
        "engine_version": "1.2.3",
        "config": {"index_mode": "default"},
        "storage_identity": "volume-1",
    }
    record_prepared_target(
        target_dir, **args,
        verification={"verified": False, "level": "transport-only"},
    )
    with pytest.raises(DatasetCacheError, match="unverified"):
        validate_prepared_target(target_dir, **{k: v for k, v in args.items() if k != "dataset"},
                                 dataset_id=dataset.manifest["dataset_id"])

    record_prepared_target(
        target_dir, **args,
        verification={"verified": True, "level": "counts-and-content"},
        evidence={"resource_counts": {"Patient": 5}},
    )
    ready = validate_prepared_target(
        target_dir, dataset_id=dataset.manifest["dataset_id"], engine="engine-a",
        engine_version="1.2.3", config={"index_mode": "default"},
        storage_identity="volume-1",
    )
    assert ready["verification"]["level"] == "counts-and-content"
    with pytest.raises(DatasetCacheError, match="identity mismatch"):
        validate_prepared_target(
            target_dir, dataset_id=dataset.manifest["dataset_id"], engine="engine-a",
            engine_version="1.2.4", config={"index_mode": "default"},
            storage_identity="volume-1",
        )
