"""Unified catalog and plan invariants."""
from __future__ import annotations

import pytest

from cqf_bench.scenarios import ScenarioCatalogError, build_plan, load_catalog, load_suite


ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def test_load_existing_suites_without_renaming_ids():
    conf = load_suite(ROOT / "bench/scenarios/tpcqf")
    fixtures = load_suite(ROOT / "bench/scenarios/blaze-derived")
    core = load_suite(ROOT / "bench/scenarios/core")
    assert len(conf) >= 20
    assert {s.id for s in fixtures} == {f"Q{i:02d}" for i in range(10, 20)}
    assert len({s.id for s in conf + fixtures}) == len(conf) + len(fixtures)
    assert [s.id for s in core] == [f"Q{i:02d}" for i in range(1, 10)]


def test_catalog_rejects_duplicate_ids(tmp_path):
    for name in ("one", "two"):
        suite = tmp_path / name
        (suite / "X").mkdir(parents=True)
        (suite / "X" / "scenario.yaml").write_text("id: DUP\n")
    with pytest.raises(ScenarioCatalogError, match="duplicate scenario id DUP"):
        load_catalog([tmp_path / "one", tmp_path / "two"])


def test_plan_is_deterministic_and_carries_protocol(tmp_path):
    scenarios = load_suite(ROOT / "bench/scenarios/blaze-derived")
    a = build_plan(scenarios, engines=["a", "b"], workload="population",
                   dataset_id="d1", artifact_set_id="a1", repetitions=3)
    b = build_plan(scenarios, engines=["a", "b"], workload="population",
                   dataset_id="d1", artifact_set_id="a1", repetitions=3)
    assert a == b
    assert a["schema"] == "cqf-bench-run-plan-v1"
    assert a["protocol"]["repetitions"] == 3
    assert a["plan_id"]
