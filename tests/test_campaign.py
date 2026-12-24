"""Campaign comparison and profile validation."""
from __future__ import annotations

from pathlib import Path

import pytest

from cqf_bench import campaign, profiles
from cqf_bench.scenarios import build_plan, load_suite


ROOT = Path(__file__).resolve().parents[1]


def _run(trials_a=("PASS",), **executed):
    scenarios = load_suite(ROOT / "bench/scenarios/core")[:1]
    plan = build_plan(scenarios, engines=["a", "b"], workload="patient", dataset_id="d1",
                      artifact_set_id="a1", repetitions=len(trials_a))

    def engine(name, statuses):
        return {"engine": name, "timing": {"p50": 1}, "trials": [
            {"scenarios": [{"id": "Q01", "status": s, "passed": s == "PASS"}]} for s in statuses]}

    results = {"plan_id": plan["plan_id"],
               "executed": {"dataset_id": "d1", "artifact_set_id": "a1", "mode": "per-patient",
                            "timeout_seconds": 120.0, **executed},
               "engines": [engine("a", trials_a), engine("b", ["UNSUPPORTED"] * len(trials_a))]}
    return plan, results


def test_profile_loads_and_campaign_discloses_comparability():
    profile = profiles.load(ROOT / "bench/profiles/synthea-tiny-smoke.yaml")
    output = campaign.compare(*_run(), profile=profile, hardware_label="local")
    assert output["comparable"] is True, output["noncomparable_reasons"]
    assert output["coverage"]["a"]["pass"] == 1
    assert output["coverage"]["b"]["unsupported"] == 1
    # skipping the work must not earn a time
    assert output["coverage"]["a"]["timing"] and output["coverage"]["b"]["timing"] is None


def test_failure_in_a_later_trial_is_not_hidden():
    output = campaign.compare(*_run(("PASS", "ERROR", "PASS")))
    assert output["coverage"]["a"] == {"total": 1, "pass": 0, "unsupported": 0, "error": 1,
                                       "timing": None}
    assert output["scenario_matrix"][0]["engines"]["a"]["status"] == "ERROR"


@pytest.mark.parametrize("change, reason", [
    ({"dataset_id": "other"}, "executed dataset does not match the plan"),
    ({"artifact_set_id": "other"}, "executed artifact set does not match the plan"),
    ({"mode": "measure"}, "executed mode does not match the plan"),
    ({"timeout_seconds": 5.0}, "executed timeout does not match the plan"),
])
def test_results_that_did_not_follow_the_plan_are_not_comparable(change, reason):
    output = campaign.compare(*_run(**change))
    assert output["comparable"] is False and output["noncomparable_reasons"] == [reason]


def test_results_from_another_plan_or_missing_an_engine_are_not_comparable():
    plan, results = _run()
    results["plan_id"] = "other"
    results["engines"].pop()
    reasons = campaign.compare(plan, results)["noncomparable_reasons"]
    assert "results belong to a different plan" in reasons
    assert "engines run do not match the plan" in reasons
