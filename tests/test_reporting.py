"""Report summaries: failures earn no time, and mismatched files are never merged silently."""
from __future__ import annotations

from cqf_bench.reporting import build_summary, render_html, render_markdown


def _query(sid, passed, p50):
    return {"id": sid, "passed": passed, "status": "PASS" if passed else "FAIL",
            "latency_ms": {"p50": p50, "p95": p50}}


def _render(results):
    summary = build_summary(results)
    return summary, render_markdown(summary), render_html(summary)


def test_failed_query_earns_no_latency():
    summary, md, html = _render([{"engine": "e", "scale": 5, "mode": "per-patient",
                                  "scenarios": [_query("Q01", True, 50.0),
                                                _query("Q02", False, 2.0)]}])
    assert summary["engines"][0]["median_p50"] == 50.0
    assert "2.0ms" not in md and "2.0ms" not in html


def test_fixture_and_conf_files_render_with_query_results():
    summary, md, _ = _render([
        {"engine": "e", "suite": "CONF", "scenarios": [
            {"id": "CONF001", "conformance": "fail", "http_status": None, "passed": False}]},
        {"engine": "e", "suite": "Q", "scenarios": [
            {"id": "Q10", "passed": True, "status": "PASS"},
            {"id": "Q11", "passed": False, "status": "NOT_RUN"}]},
        {"engine": "e", "scale": 5, "mode": "per-patient", "pool_sha256": "abc",
         "scenarios": [_query("Q01", True, 1.0)]},
    ])
    assert [e["name"] for e in summary["engines"]] == ["e (CONF)", "e (fixtures)", "e"]
    assert (summary["scale"], summary["pool_sha256"]) == (5, "abc")
    assert not summary["conflicts"] and "Not directly comparable" not in md


def test_files_that_disagree_are_flagged():
    base = {"mode": "per-patient", "pool_sha256": "abc", "scenarios": [_query("Q01", True, 1.0)]}
    summary, md, html = _render([{"engine": "a", "scale": 5, **base},
                                 {"engine": "b", "scale": 9, **base}])
    assert summary["scale"] is None and summary["conflicts"] == {"scale": [5, 9]}
    assert "scale (5, 9)" in md and "scale (5, 9)" in html
