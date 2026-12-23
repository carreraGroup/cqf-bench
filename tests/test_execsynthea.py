"""Synthea per-patient runner: request-building, answer-key comparison, capability probe.

A fake engine (monkeypatched HTTP) answers per-patient $evaluate so we can validate the
runner end-to-end without a live server. `execsynthea` binds `_http` at import, so we patch
`execsynthea._http` (not `loading._http`).
"""
from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

import re

from cqf_bench import execsynthea, expander, querycatalog
from cqf_bench.loading import EngineConfig

SCALE = 6  # 3-patient pool → 2 tiles → 6 patients


def _tiled_to_base(pool_dir, manifest):
    k, maxp = expander.resolve_tiles(manifest["scale"], scale=SCALE)
    return dict(expander.iter_expanded_patient_ids(pool_dir, manifest, k, 0, maxp))


def _param(expr, val):
    if isinstance(val, bool):
        return {"name": expr, "valueBoolean": val}
    return {"name": expr, "valueInteger": int(val)}


def _make_executor(mini_pool, answer_key, catalog_dir):
    out, man = mini_pool
    cfg = EngineConfig(name="fake", base_url="http://stub")
    return execsynthea.SyntheaExecutor(cfg, out, man, catalog_dir, answer_key, scale=SCALE, seed=0)


def test_correct_engine_passes_all(mini_pool, answer_key, catalog_dir, monkeypatch):
    out, man = mini_pool
    t2b = _tiled_to_base(out, man)

    def fake_http(method, url, *, body=None, headers, timeout):
        if method == "PUT":
            return (200, {}, b"{}")
        qs = parse_qs(urlparse(url).query)
        subj = qs["subject"][0].split("/")[-1]
        expr = qs["expression"][0]
        val = answer_key["queries"][expr]["per_patient"][t2b[subj]]
        return (200, {}, json.dumps({"resourceType": "Parameters",
                                     "parameter": [_param(expr, val)]}).encode())

    monkeypatch.setattr(execsynthea, "_http", fake_http)
    records = _make_executor(mini_pool, answer_key, catalog_dir).run_all()
    assert {r["id"] for r in records} == {"Q01", "Q02", "Q03", "Q04", "Q05", "Q06", "Q07", "Q08", "Q09"}
    for r in records:
        assert r["passed"] is True, r
        assert r["correct"] == r["requests"] == SCALE
        # engine fully agrees with the tally → populations match (composed K×)
        assert r["engine_population"] == r["expected_population"]


def test_capability_probe_marks_unsupported(mini_pool, answer_key, catalog_dir, monkeypatch):
    def fake_http(method, url, *, body=None, headers, timeout):
        if method == "PUT":
            return (200, {}, b"{}")
        return (501, {}, b"not implemented")  # engine has no Library/$evaluate

    monkeypatch.setattr(execsynthea, "_http", fake_http)
    records = _make_executor(mini_pool, answer_key, catalog_dir).run_all()
    for r in records:
        assert r["conformance"] == "unsupported"
        assert r["status"] == "UNSUPPORTED"
        assert r["passed"] is True          # unsupported is informative, not a failure
        assert "requests" not in r          # short-circuited on the first probe


def test_measure_mode_correct_and_reports_throughput(mini_pool, answer_key, catalog_dir, monkeypatch):
    out, man = mini_pool
    t2b = _tiled_to_base(out, man)

    def exp_pop(qid):
        q = answer_key["queries"][qid]
        return sum(1 for b in t2b.values()
                   if execsynthea._qualifies(q["result_type"], q["per_patient"][b]))

    mid2qid = {querycatalog.measure_id(q["id"]): q["id"] for q in querycatalog.queries()}

    def fake_http(method, url, *, body=None, headers, timeout):
        if method == "PUT":
            return (200, {}, b"{}")
        mid = re.search(r"/Measure/([^/]+)/\$evaluate-measure", url).group(1)
        report = {"resourceType": "MeasureReport", "group": [{"population": [
            {"code": {"coding": [{"code": "initial-population"}]}, "count": exp_pop(mid2qid[mid])}]}]}
        return (200, {}, json.dumps(report).encode())

    monkeypatch.setattr(execsynthea, "_http", fake_http)
    records = _make_executor(mini_pool, answer_key, catalog_dir).run_all(mode="measure")
    assert {r["id"] for r in records} == {"Q01", "Q02", "Q03", "Q04", "Q05", "Q06", "Q07", "Q08", "Q09"}
    for r in records:
        assert r["mode"] == "measure"
        assert r["passed"] is True, r
        assert r["engine_population"] == r["expected_population"]
        assert r["patients_per_second"] is not None  # correct → throughput credited


def test_measure_mode_unsupported(mini_pool, answer_key, catalog_dir, monkeypatch):
    def fake_http(method, url, *, body=None, headers, timeout):
        return (200, {}, b"{}") if method == "PUT" else (501, {}, b"nope")

    monkeypatch.setattr(execsynthea, "_http", fake_http)
    records = _make_executor(mini_pool, answer_key, catalog_dir).run_all(mode="measure")
    for r in records:
        assert r["conformance"] == "unsupported" and r["passed"] is True


def test_wrong_engine_fails(mini_pool, answer_key, catalog_dir, monkeypatch):
    out, man = mini_pool
    t2b = _tiled_to_base(out, man)

    def fake_http(method, url, *, body=None, headers, timeout):
        if method == "PUT":
            return (200, {}, b"{}")
        qs = parse_qs(urlparse(url).query)
        expr = qs["expression"][0]
        val = answer_key["queries"][expr]["per_patient"][t2b[qs["subject"][0].split("/")[-1]]]
        wrong = (not val) if isinstance(val, bool) else int(val) + 1  # deliberately off
        return (200, {}, json.dumps({"resourceType": "Parameters",
                                     "parameter": [_param(expr, wrong)]}).encode())

    monkeypatch.setattr(execsynthea, "_http", fake_http)
    records = _make_executor(mini_pool, answer_key, catalog_dir).run_all()
    for r in records:
        assert r["passed"] is False
        assert r["status"] == "FAIL"
        assert r["correct"] < r["requests"]
        # latency is correctness-gated → nothing credited when every answer is wrong
        assert r["latency_ms"]["p50"] is None


def test_artifact_install_reuses_only_matching_server_content(
    mini_pool, answer_key, catalog_dir, monkeypatch, tmp_path
):
    state = {}
    calls = []

    def fake_http(method, url, *, body=None, headers, timeout):
        calls.append((method, url))
        if method == "GET":
            if url in state:
                return 200, {}, json.dumps(state[url]).encode()
            return 404, {}, b"{}"
        if method == "PUT":
            state[url] = json.loads(body)
            return 200, {}, b"{}"
        raise AssertionError((method, url))

    monkeypatch.setattr(execsynthea, "_http", fake_http)
    first = _make_executor(mini_pool, answer_key, catalog_dir)
    first.artifact_state = tmp_path / "install.json"
    evidence1 = first.preload()
    assert evidence1["installed"] == 11
    assert evidence1["reused"] == 0

    calls.clear()
    second = _make_executor(mini_pool, answer_key, catalog_dir)
    second.artifact_state = tmp_path / "install.json"
    evidence2 = second.preload()
    assert evidence2["installed"] == 0
    assert evidence2["reused"] == 11
    assert not any(method == "PUT" for method, _url in calls)
