"""Fixture runner wiring: loads Q10-Q19, resets between them, evaluates, compares to the
published counts. A stateful fake engine returns the expected count per fixture so we exercise
the runner without a live server (the live cross-engine reproduction is a separate concern).
"""
from __future__ import annotations

import json
from pathlib import Path

from cqf_bench import execfixtures
from cqf_bench.loading import EngineConfig

SUITE = Path(__file__).resolve().parents[1] / "bench" / "scenarios" / "blaze-derived"


EMPTY = (200, {}, b'{"resourceType": "Bundle", "total": 0}')  # also answers the reset check


def test_suite_loads_all_fixtures():
    scenarios = execfixtures.load_fixture_suite(SUITE)
    assert len(scenarios) == 10
    for s in scenarios:
        assert (s.get("expected") or {}).get("first_population_count") is not None
        assert s["_bundle"].exists()


def test_runner_reproduces_expected_counts(monkeypatch):
    scenarios = execfixtures.load_fixture_suite(SUITE)
    expected_by_order = [(s["expected"] or {}).get("first_population_count") for s in scenarios]
    state = {"eval": 0}

    def fake_http(method, url, *, body=None, headers, timeout):
        if "$evaluate-measure" in url:
            exp = expected_by_order[state["eval"]]
            state["eval"] += 1
            report = {"resourceType": "MeasureReport", "group": [{"population": [
                {"code": {"coding": [{"code": "initial-population"}]}, "count": exp}]}]}
            return (200, {}, json.dumps(report).encode())
        return EMPTY  # $clear-cache, reset, load bundle

    monkeypatch.setattr(execfixtures, "_http", fake_http)
    cfg = EngineConfig(name="fake", base_url="http://stub", isolation="dedicated-fixture")
    records = execfixtures.FixtureRunner(cfg, SUITE).run_all()
    assert len(records) == 10
    for r in records:
        assert r["passed"] is True, r
        assert r["status"] == "PASS"
        assert r["engine_population"] == r["expected_population"]


def test_runner_flags_disagreement(monkeypatch):
    def fake_http(method, url, *, body=None, headers, timeout):
        if "$evaluate-measure" in url:
            report = {"resourceType": "MeasureReport", "group": [{"population": [
                {"code": {"coding": [{"code": "initial-population"}]}, "count": 999}]}]}
            return (200, {}, json.dumps(report).encode())
        return EMPTY

    monkeypatch.setattr(execfixtures, "_http", fake_http)
    cfg = EngineConfig(name="fake", base_url="http://stub", isolation="dedicated-fixture")
    records = execfixtures.FixtureRunner(cfg, SUITE).run_all()
    assert all(r["passed"] is False for r in records)  # 999 != any published count


def test_fixture_runner_refuses_nonisolated_engine():
    cfg = EngineConfig(name="fake", base_url="http://stub", isolation="performance-target")
    records = execfixtures.FixtureRunner(cfg, SUITE).run_all()
    assert len(records) == 10
    assert all(r["status"] == "NOT_RUN" for r in records)


def test_fixture_without_a_response_does_not_end_the_run(monkeypatch):
    def fake_http(method, url, *, body=None, headers, timeout):
        if "$evaluate-measure" in url:
            raise TimeoutError("timed out")
        return EMPTY

    monkeypatch.setattr(execfixtures, "_http", fake_http)
    cfg = EngineConfig(name="fake", base_url="http://stub", isolation="dedicated-fixture")
    records = execfixtures.FixtureRunner(cfg, SUITE).run_all()
    assert len(records) == 10
    assert all(r["status"] == "TIMEOUT" and r["passed"] is False for r in records)


def _requests(monkeypatch, adapter, count=0):
    calls = []

    def fake_http(method, url, *, body=None, headers, timeout):
        calls.append((method, url, body))
        return (200, {}, json.dumps({"total": count}).encode())

    monkeypatch.setattr(execfixtures, "_http", fake_http)
    cfg = EngineConfig(name="fake", base_url="http://stub", cqf_base_path="/cqf",
                       adapter=adapter, isolation="dedicated-fixture")
    return execfixtures.FixtureRunner(cfg, SUITE, scenario_ids={"Q10"}).run_all(), calls


def test_generic_engine_uses_standard_fhir_for_load_and_reset(monkeypatch):
    _, calls = _requests(monkeypatch, "hapi-cqf-ruler")
    bundles = [json.loads(body) for method, url, body in calls
               if (method, url) == ("POST", "http://stub/fhir")]
    assert {e["request"]["method"] for e in bundles[0]["entry"]} == {"DELETE"}
    assert {e["request"]["method"] for e in bundles[1]["entry"]} == {"PUT"}
    assert not any("/data/" in url for _, url, _ in calls)


def test_mercury_keeps_its_data_api(monkeypatch):
    _, calls = _requests(monkeypatch, "mercury-cqf")
    assert ("POST", "http://stub/cqf/data/bundle") in [(m, u) for m, u, _ in calls]


def test_leftover_patients_invalidate_a_fixture(monkeypatch):
    records, calls = _requests(monkeypatch, "hapi-cqf-ruler", count=3)
    assert records[0]["status"] == "ERROR" and "not empty" in records[0]["errors"][0]
    assert not any("$evaluate-measure" in url for _, url, _ in calls)
