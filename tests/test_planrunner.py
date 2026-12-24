"""Plan runner dispatch and exact scenario filtering."""
from __future__ import annotations

import time
from pathlib import Path

from cqf_bench.loading import EngineConfig
from cqf_bench.planrunner import execute_plan
from cqf_bench.scenarios import build_plan, load_suite


ROOT = Path(__file__).resolve().parents[1]


def test_plan_runner_dispatches_conf_and_fixture_suites(monkeypatch):
    conf = load_suite(ROOT / "bench/scenarios/tpcqf")[:2]
    fixture = load_suite(ROOT / "bench/scenarios/blaze-derived")[:1]
    plan = build_plan(conf + fixture, engines=["fake"], workload="conformance")

    def fake_http(method, url, *, body=None, headers, timeout):
        if "$evaluate-measure" in url:
            return 200, {}, b'{"resourceType":"MeasureReport","group":[{"population":[{"code":{"coding":[{"code":"initial-population"}]},"count":2}]}]}'
        return 200, {}, b"{}"

    monkeypatch.setattr("cqf_bench.execconf._http", fake_http)
    monkeypatch.setattr("cqf_bench.execfixtures._http", fake_http)
    result = execute_plan(plan, [EngineConfig(name="fake", base_url="http://stub")])
    records = result["engines"][0]["scenarios"]
    assert {r["id"] for r in records} == {conf[0].id, conf[1].id, fixture[0].id}
    assert all("status" in r for r in records)


def test_plan_runner_records_repeated_trials(monkeypatch):
    conf = load_suite(ROOT / "bench/scenarios/tpcqf")[:1]
    plan = build_plan(conf, engines=["fake"], workload="conformance", repetitions=2, warmups=1)

    monkeypatch.setattr("cqf_bench.execconf._http", lambda *args, **kwargs: (200, {}, b"{}"))
    result = execute_plan(plan, [EngineConfig(name="fake", base_url="http://stub")])
    engine = result["engines"][0]
    assert [trial["trial"] for trial in engine["trials"]] == [0, 1]
    assert engine["timing"]["count"] == 2
    assert engine["scenarios"][0]["trial"] == 0


def test_plan_runner_dispatches_core_q_to_synthea_executor(
    monkeypatch, mini_pool, answer_key, catalog_dir
):
    core = load_suite(ROOT / "bench/scenarios/core")[:1]
    plan = build_plan(core, engines=["fake"], workload="patient")

    def fake_http(method, url, *, body=None, headers, timeout):
        if method == "PUT":
            return 200, {}, b"{}"
        if "/$evaluate?" in url:
            return 200, {}, b'{"parameter":[{"name":"Q01","valueBoolean":true}]}'
        return 200, {}, b"{}"

    monkeypatch.setattr("cqf_bench.execsynthea._http", fake_http)
    pool, manifest = mini_pool
    result = execute_plan(
        plan, [EngineConfig(name="fake", base_url="http://stub")],
        core_context={"pool_dir": pool, "pool_manifest": manifest,
                      "catalog_dir": catalog_dir, "answer_key": answer_key,
                      "scale": 3, "mode": "per-patient"},
    )
    record = result["engines"][0]["scenarios"][0]
    assert record["id"] == "Q01"
    assert record["status"] == "PASS"


def test_plan_timing_excludes_setup_and_records_what_ran(
    monkeypatch, mini_pool, answer_key, catalog_dir
):
    core = load_suite(ROOT / "bench/scenarios/core")[:1]
    plan = build_plan(core, engines=["fake"], workload="patient", repetitions=3)
    installs = []

    def fake_http(method, url, *, body=None, headers, timeout):
        if method == "PUT":
            installs.append(url)
            time.sleep(0.05)
        return 200, {}, b'{"parameter":[{"name":"Q01","valueBoolean":true}]}'

    monkeypatch.setattr("cqf_bench.execsynthea._http", fake_http)
    pool, manifest = mini_pool
    result = execute_plan(
        plan, [EngineConfig(name="fake", base_url="http://stub")], timeout=9.0,
        core_context={"pool_dir": pool, "pool_manifest": manifest, "catalog_dir": catalog_dir,
                      "answer_key": answer_key, "scale": 3, "mode": "per-patient",
                      "dataset_id": "d1"},
    )
    assert len(installs) == len(set(installs)) == 11  # installed once, not once per trial
    assert result["engines"][0]["timing"]["max"] < 0.05
    assert result["executed"]["dataset_id"] == "d1"
    assert result["executed"]["timeout_seconds"] == 9.0
