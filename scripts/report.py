#!/usr/bin/env python3
"""cqf-bench report — render execute results into a branded HTML + Markdown report.

Takes one or more per-engine results JSON files (from execute.py) and produces a
combined report. Run engines together (sequential) for one report, or run them
separately and pass all their JSONs here to merge.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench.reporting import build_summary, load_results, render_html, render_markdown  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="report.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results", type=Path, nargs="*",
                    help="results JSON files (default: all *.json under --dir)")
    ap.add_argument("--dir", type=Path, default=Path("results"),
                    help="directory of results JSON when none given (default results/)")
    ap.add_argument("--out", type=Path, default=Path("results/report"),
                    help="output path stem (writes .html and .md)")
    args = ap.parse_args()

    paths = args.results or sorted(args.dir.glob("*.json"))
    paths = [p for p in paths if p.name != "report.json"]
    if not paths:
        raise SystemExit(f"no results JSON found (looked in {args.dir})")

    results = load_results(paths)
    if not results:
        raise SystemExit("no valid engine results in the given files")
    summary = build_summary(results)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    html_path = args.out.with_suffix(".html")
    md_path = args.out.with_suffix(".md")
    html_path.write_text(render_html(summary))
    md_path.write_text(render_markdown(summary))

    print(f"rendered {len(results)} engine(s), {len(summary['scenario_ids'])} scenarios from "
          f"{len(paths)} file(s):")
    for e in summary["engines"]:
        med = e["median_p50"]
        med_str = f"{med:.1f}ms" if med is not None else "—"
        print(f"  {e['name']:24s} {e['passed']}/{e['total']} correct  median p50 {med_str}")
    print(f"  -> {html_path}")
    print(f"  -> {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
