"""Campaign comparison and profile validation."""
from __future__ import annotations

from pathlib import Path

from cqf_bench import campaign, profiles
from cqf_bench.scenarios import build_plan, load_suite


ROOT = Path(__file__).resolve().parents[1]


def test_profile_loads_and_campaign_discloses_comparability():
    profile = profiles.load(ROOT / "bench/profiles/synthea-tiny-smoke.yaml")
    scenarios = load_suite(ROOT / "bench/scenarios/core")[:1]
    plan = build_plan(scenarios, engines=["a", "b"], workload="patient",
                      dataset_id="d1", artifact_set_id="a1")
    results = {"engines": [
        {"engine": "a", "timing": {"p50": 1},
         "scenarios": [{"id": "Q01", "status": "PASS", "passed": True}]},
        {"engine": "b", "timing": {"p50": 2},
         "scenarios": [{"id": "Q01", "status": "UNSUPPORTED", "passed": True}]},
    ]}
    output = campaign.compare(plan, results, profile=profile, hardware_label="local")
    assert output["comparable"] is True
    assert output["coverage"]["a"]["pass"] == 1
    assert output["coverage"]["b"]["unsupported"] == 1
