"""Pool registry resolution: tier names, explicit paths, and clear errors for
unknown/unpublished tiers (run from the repo root, as CI does)."""
from __future__ import annotations

from pathlib import Path

import pytest

from cqf_bench import pools

REPO = Path(__file__).resolve().parents[1]
REGISTRY = REPO / "bench" / "pools" / "registry.yaml"


def test_resolve_tiny_tier():
    p = pools.resolve_pool("tiny", registry_path=REGISTRY)
    assert (p / "manifest.json").exists()


def test_resolve_explicit_pool_dir():
    d = REPO / "bench" / "pools" / "tiny"
    assert pools.resolve_pool(str(d)) == d


def test_unknown_tier_raises():
    with pytest.raises(KeyError):
        pools.resolve_pool("nope", registry_path=REGISTRY)


def test_unpublished_tier_raises():
    with pytest.raises(RuntimeError):
        pools.resolve_pool("standard", registry_path=REGISTRY)


def test_tiny_pool_sha_matches_registry():
    import json
    reg = pools.load_registry(REGISTRY)
    manifest = json.loads((REPO / "bench" / "pools" / "tiny" / "manifest.json").read_text())
    assert manifest["pool_sha256"] == reg["pools"]["tiny"]["pool_sha256"]
