"""Report rendering — turn execute results JSON into a branded report.

Renders one or more per-engine results files (from execute.py) into a
self-contained HTML report and a Markdown report. Correctness first, latency
second; latency is only meaningful where a scenario is correct.

Branding: Carrera Group, accent #1a5fb4 (light) / #62a0ea (dark).
"""
from __future__ import annotations

import html
import json
from pathlib import Path

ACCENT = "#1a5fb4"
ACCENT_DARK = "#62a0ea"
PASS = "#2ec27e"
FAIL = "#e01b24"
MUTED = "#6b7280"


def load_results(paths: list[Path]) -> list[dict]:
    out = []
    for p in paths:
        doc = json.loads(p.read_text())
        if "error" not in doc and "scenarios" in doc:
            out.append(doc)
    return out


def _credited(scenario: dict, stat: str) -> float | None:
    """A latency stat, only for a passing timed query (CONF probes are untimed)."""
    if scenario.get("conformance") or not scenario.get("passed"):
        return None
    return (scenario.get("latency_ms") or {}).get(stat)


def _column_name(result: dict) -> str:
    """Tell apart the several result files one engine can produce."""
    if result.get("mode") == "measure":
        return f"{result['engine']} (measure)"
    if "suite" in result:  # execute_conf.py / execute_fixtures.py
        return f"{result['engine']} ({'CONF' if result['suite'] == 'CONF' else 'fixtures'})"
    return result["engine"]


def _conflict_note(summary: dict) -> str | None:
    if not summary.get("conflicts"):
        return None
    names = {"scale": "scale", "mode": "mode", "pool_sha256": "pool"}
    parts = [f"{names[k]} ({', '.join(str(v)[:16] for v in values)})"
             for k, values in summary["conflicts"].items()]
    return "Not directly comparable: these results differ in " + "; ".join(parts) + "."


def build_summary(results: list[dict]) -> dict:
    """Aggregate per-engine results into engines + a scenario x engine matrix."""
    engines = []
    scenario_ids: list[str] = []
    seen = set()
    for r in results:
        passed = sum(1 for s in r["scenarios"] if s["passed"])
        total = len(r["scenarios"])
        # Only a query that passed earns a time: the correct subset of a failing query is not
        # a fair sample.
        # Headline latency is over CAP scenarios with a credited (correctness-gated)
        # timing only: CONF probes are untimed, and a CAP scenario with zero correct
        # responses has None stats. Aggregating those in would misstate speed.
        p50s = sorted(v for s in r["scenarios"] if (v := _credited(s, "p50")) is not None)
        p95s = [v for s in r["scenarios"] if (v := _credited(s, "p95")) is not None]
        engines.append({
            "name": _column_name(r), "scale": r.get("scale"), "mode": r.get("mode"),
            "pool_sha256": r.get("pool_sha256"), "adapter": r.get("adapter", ""),
            "passed": passed, "total": total,
            "pass_pct": 100.0 * passed / total if total else 0.0,
            "median_p50": p50s[len(p50s) // 2] if p50s else None,
            "max_p95": max(p95s) if p95s else None,
            "seconds": r.get("seconds", 0.0), "patients": r.get("patients"),
            "by_id": {s["id"]: s for s in r["scenarios"]},
        })
        for s in r["scenarios"]:
            if s["id"] not in seen:
                seen.add(s["id"])
                scenario_ids.append(s["id"])
    # Fixture and CONF files carry no scale, mode or pool. Files that disagree must not be
    # published under one heading, so those fields are reported as conflicts instead.
    meta, conflicts = {}, {}
    for field in ("scale", "mode", "pool_sha256"):
        values = list(dict.fromkeys(e[field] for e in engines if e[field] is not None))
        meta[field] = values[0] if len(values) == 1 else None
        if len(values) > 1:
            conflicts[field] = values
    return {
        "engines": engines, "scenario_ids": scenario_ids, "conflicts": conflicts,
        "scale": meta.get("scale"), "mode": meta.get("mode"),
        # The pool hash identifies the exact data a run used — the provenance a published
        # result must cite (see docs/CQL_BENCHMARK_SPEC.md §7).
        "pool_sha256": meta.get("pool_sha256"),
    }


def _fmt_ms(v: float | None) -> str:
    if v is None:  # no correctness-gated timing to report
        return "—"
    return f"{v:.0f}ms" if v >= 10 else f"{v:.1f}ms"


def _lat_key(v: float | None) -> float:
    """Sort key that puts engines with no credited latency last."""
    return v if v is not None else float("inf")


# ---- Markdown ---------------------------------------------------------------
def render_markdown(summary: dict) -> str:
    eng = summary["engines"]
    lines = ["# CQF Bench results", ""]
    if summary.get("scale"):
        bits = [f"scale {summary['scale']:,}"]
        if summary.get("mode"):
            bits.append(f"mode `{summary['mode']}`")
        if summary.get("pool_sha256"):
            bits.append(f"pool `{summary['pool_sha256'][:16]}`")
        lines.append("_" + " · ".join(bits) + "_\n")

    note = _conflict_note(summary)
    if note:
        lines.append(f"> ⚠️ {note}\n")

    lines += ["## Scorecard", "",
              "| Engine | Correct | Pass % | Median p50 | Max p95 | Total |",
              "|---|---:|---:|---:|---:|---:|"]
    for e in sorted(eng, key=lambda x: (-x["pass_pct"], _lat_key(x["median_p50"]))):
        lines.append(f"| **{e['name']}** | {e['passed']}/{e['total']} | {e['pass_pct']:.0f}% | "
                     f"{_fmt_ms(e['median_p50'])} | {_fmt_ms(e['max_p95'])} | {e['seconds']:.1f}s |")
    lines.append("")

    lines += ["## Scenarios (correctness · p50 latency)", "",
              "| Scenario | " + " | ".join(e["name"] for e in eng) + " |",
              "|---" + "|---" * len(eng) + "|"]
    conf_md = {"success": "🟢 ok", "unsupported": "⚪ n/s", "warning": "🟡 warn",
               "fail": "🔴 fail", "unexpected": "🔴 ?"}
    for sid in summary["scenario_ids"]:
        cells = []
        for e in eng:
            s = e["by_id"].get(sid)
            if not s:
                cells.append("—")
            elif s.get("conformance"):
                cells.append(conf_md.get(s["conformance"], s["conformance"]))
            else:
                mark = "✅" if s["passed"] else "❌"
                cells.append(f"{mark} {_fmt_ms(_credited(s, 'p50'))}")
        lines.append(f"| `{sid}` | " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)


# ---- HTML (self-contained) --------------------------------------------------
def _latency_chart(eng: list[dict]) -> str:
    rows = sorted((e for e in eng if e["median_p50"] is not None),
                  key=lambda x: x["median_p50"])
    if not rows:  # no engine produced a correct, timed response
        return ('<p style="color:#6b7280;font-size:13px;margin:0">'
                'No correctness-gated latency to chart.</p>')
    w, bar_h, gap, pad = 560, 26, 14, 130
    mx = max((e["median_p50"] for e in rows), default=1) or 1
    h = pad // 4 + len(rows) * (bar_h + gap) + 10
    svg = [f'<svg viewBox="0 0 {w} {h}" width="100%" font-family="system-ui,sans-serif">']
    for i, e in enumerate(rows):
        y = 8 + i * (bar_h + gap)
        bw = max(2, (w - pad - 70) * e["median_p50"] / mx)
        svg.append(f'<text x="{pad-8}" y="{y+bar_h/2+4}" text-anchor="end" font-size="13" fill="#334155">'
                   f'{html.escape(e["name"])}</text>')
        svg.append(f'<rect x="{pad}" y="{y}" width="{bw:.0f}" height="{bar_h}" rx="4" fill="{ACCENT}"/>')
        svg.append(f'<text x="{pad+bw+8:.0f}" y="{y+bar_h/2+4}" font-size="12" fill="#475569">'
                   f'{_fmt_ms(e["median_p50"])}</text>')
    svg.append("</svg>")
    return "".join(svg)


def render_html(summary: dict) -> str:
    eng = summary["engines"]
    ranked = sorted(eng, key=lambda x: (-x["pass_pct"], _lat_key(x["median_p50"])))

    cards = []
    for e in ranked:
        color = PASS if e["passed"] == e["total"] else (FAIL if e["passed"] == 0 else "#e5a50a")
        cards.append(f"""
        <div class="card">
          <div class="cardname">{html.escape(e['name'])}</div>
          <div class="big" style="color:{color}">{e['passed']}/{e['total']}</div>
          <div class="sub">{e['pass_pct']:.0f}% correct</div>
          <div class="metrics"><span>median p50<b>{_fmt_ms(e['median_p50'])}</b></span>
            <span>max p95<b>{_fmt_ms(e['max_p95'])}</b></span></div>
        </div>""")

    head = []
    for e in eng:
        head.append(f"<th>{html.escape(e['name'])}</th>")
    body = []
    for sid in summary["scenario_ids"]:
        tds = [f'<td class="sid">{html.escape(sid)}</td>']
        conf_cls = {"success": "ok", "unsupported": "na", "warning": "warn",
                    "fail": "bad", "unexpected": "bad"}
        for e in eng:
            s = e["by_id"].get(sid)
            if not s:
                tds.append('<td class="na">—</td>')
            elif s.get("conformance"):
                b = s["conformance"]
                tds.append(f'<td class="{conf_cls.get(b, "warn")}"><span class="mk">{html.escape(b)}</span>'
                           f'<span class="lat">{s["http_status"] or "—"}</span></td>')
            else:
                cls = "ok" if s["passed"] else "bad"
                mark = "✓" if s["passed"] else "✗"
                tds.append(f'<td class="{cls}"><span class="mk">{mark}</span>'
                           f'<span class="lat">{_fmt_ms(_credited(s, "p50"))}</span></td>')
        body.append("<tr>" + "".join(tds) + "</tr>")

    meta = ""
    if summary.get("scale"):
        bits = [f"scale {summary['scale']:,}"]
        if summary.get("mode"):
            bits.append(f"mode <code>{html.escape(str(summary['mode']))}</code>")
        if summary.get("pool_sha256"):
            bits.append(f"pool <code>{html.escape(str(summary['pool_sha256'])[:16])}</code>")
        meta = " · ".join(bits)
    note = _conflict_note(summary)
    if note:
        meta += ("<br>" if meta else "") + f"⚠️ {html.escape(note)}"

    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CQF Bench results</title>
<style>
 :root{{--accent:{ACCENT};--ok:{PASS};--bad:{FAIL};--muted:{MUTED}}}
 *{{box-sizing:border-box}}
 body{{font-family:system-ui,-apple-system,Segoe UI,sans-serif;margin:0;color:#1f2328;background:#f6f8fa}}
 .wrap{{max-width:1000px;margin:0 auto;padding:32px 20px 64px}}
 header{{border-bottom:3px solid var(--accent);padding-bottom:16px;margin-bottom:24px}}
 h1{{margin:0;font-size:26px}} h1 span{{color:var(--accent)}}
 .meta{{color:var(--muted);font-size:13px;margin-top:6px}}
 h2{{font-size:16px;margin:32px 0 12px;color:#24292f}}
 .cards{{display:flex;gap:16px;flex-wrap:wrap}}
 .card{{flex:1;min-width:180px;background:#fff;border:1px solid #d0d7de;border-radius:12px;padding:18px}}
 .cardname{{font-weight:600;color:#57606a;font-size:13px;text-transform:uppercase;letter-spacing:.04em}}
 .big{{font-size:40px;font-weight:700;line-height:1.1;margin:6px 0}}
 .sub{{color:var(--muted);font-size:13px}}
 .metrics{{display:flex;gap:16px;margin-top:12px;font-size:12px;color:#57606a}}
 .metrics b{{display:block;color:#1f2328;font-size:15px}}
 .panel{{background:#fff;border:1px solid #d0d7de;border-radius:12px;padding:18px}}
 table{{border-collapse:collapse;width:100%;font-size:13px}}
 th,td{{padding:7px 10px;text-align:center;border-bottom:1px solid #eaeef2}}
 th{{background:#f6f8fa;font-weight:600;color:#57606a}}
 td.sid{{text-align:left;font-family:ui-monospace,monospace;color:#24292f}}
 td.ok .mk{{color:var(--ok);font-weight:700}} td.bad .mk{{color:var(--bad);font-weight:700}}
 td.warn .mk{{color:#e5a50a;font-weight:700}}
 td.ok{{background:rgba(46,194,126,.07)}} td.bad{{background:rgba(224,27,36,.07)}}
 td.warn{{background:rgba(229,165,10,.08)}}
 td .lat{{display:block;font-size:11px;color:var(--muted)}}
 td.na{{color:#cbd5e1}}
 footer{{margin-top:40px;color:var(--muted);font-size:12px;text-align:center}}
 a{{color:var(--accent)}}
 @media(prefers-color-scheme:dark){{body{{background:#0d1117;color:#e6edf3}}
  .card,.panel{{background:#161b22;border-color:#30363d}} th{{background:#161b22;color:#8b949e}}
  h1 span,a{{color:{ACCENT_DARK}}} header{{border-color:{ACCENT_DARK}}}
  td,th{{border-color:#21262d}} .metrics b,td.sid{{color:#e6edf3}}}}
</style></head><body><div class="wrap">
<header><h1>CQF <span>Bench</span> results</h1><div class="meta">{meta}</div></header>
<div class="cards">{''.join(cards)}</div>
<h2>Latency — median p50 per engine</h2>
<div class="panel">{_latency_chart(eng)}</div>
<h2>Scenarios — correctness &amp; p50 latency</h2>
<div class="panel" style="overflow-x:auto"><table>
<thead><tr><th style="text-align:left">Scenario</th>{''.join(head)}</tr></thead>
<tbody>{''.join(body)}</tbody></table></div>
<footer>Generated by CQF Bench · <a href="https://github.com/carreraGroup/cqf-bench">carreraGroup/cqf-bench</a></footer>
</div></body></html>"""
