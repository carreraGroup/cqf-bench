"""CONF conformance runner: status classification + a fake-engine probe run."""
from __future__ import annotations

from pathlib import Path

from cqf_bench import execconf
from cqf_bench.loading import EngineConfig

SUITE = Path(__file__).resolve().parents[1] / "bench" / "scenarios" / "tpcqf"


def test_classify_conf_buckets():
    expected = {"success": [200], "unsupported": [422], "warning": [404, 405], "fail": [500]}
    assert execconf.classify_conf(200, expected) == "success"
    assert execconf.classify_conf(422, expected) == "unsupported"
    assert execconf.classify_conf(404, expected) == "warning"
    assert execconf.classify_conf(500, expected) == "fail"
    assert execconf.classify_conf(418, expected) == "unexpected"


def test_suite_loads():
    scenarios = execconf.load_conf_scenarios(SUITE)
    assert len(scenarios) >= 20
    for s in scenarios:
        assert s["id"].startswith("CONF") and "expected_http" in s


def test_runner_classifies_and_substitutes_pid(monkeypatch):
    seen = {}

    def fake_http(method, url, *, body=None, headers, timeout):
        seen["url"] = url
        return (200, {}, b"{}")  # everything "succeeds"

    monkeypatch.setattr(execconf, "_http", fake_http)
    cfg = EngineConfig(name="fake", base_url="http://stub", cqf_base_path="/cqf")
    records = execconf.ConfRunner(cfg, SUITE, patient_id="PX").run_all()
    assert records and all(r["passed"] for r in records)         # 200 → success → pass
    assert all(r["conformance"] == "success" for r in records)
    assert all(r["status"] == "PASS" for r in records)
    assert "{patient_id}" not in seen["url"]                     # substitution happened


def test_probe_without_a_response_does_not_end_the_run(monkeypatch):
    def fake_http(*args, **kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr(execconf, "_http", fake_http)
    runner = execconf.ConfRunner(EngineConfig(name="fake", base_url="http://stub"), SUITE)
    records = runner.run_all()
    assert len(records) == len(runner.scenarios)
    assert all(r["status"] == "TIMEOUT" and r["passed"] is False for r in records)


def test_patient_id_is_substituted_in_request_bodies(monkeypatch):
    bodies = []

    def fake_http(method, url, *, body=None, headers, timeout):
        bodies.append(body or b"")
        return (200, {}, b"{}")

    monkeypatch.setattr(execconf, "_http", fake_http)
    cfg = EngineConfig(name="fake", base_url="http://stub")
    execconf.ConfRunner(cfg, SUITE, patient_id="PX").run_all()
    sent = b"".join(bodies)
    assert b"Patient/PX" in sent and b"{patient_id}" not in sent
