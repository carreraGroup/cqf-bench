#!/usr/bin/env python3
"""cqf-bench execute-fixtures — run the fixture-backed queries Q10-Q19 cross-engine.

Runs the fixture-backed queries (Q10-Q19) as external correctness anchors: for each fixture it
resets the engine (fresh-engine-state), loads the self-contained bundle, evaluates the measure,
and checks the population count against Blaze's published `first_population_count`.

Point this at a DEDICATED, EMPTY engine (fixtures reuse ids and the measure spans the whole
population) — not one loaded with a corpus.

    python scripts/execute_fixtures.py --engine mercury-fixtures
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench.execfixtures import FixtureRunner  # noqa: E402
from cqf_bench.loading import load_engines  # noqa: E402
from cqf_bench.progress import ProgressBoard  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="execute_fixtures.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", type=Path, default=Path("bench/scenarios/blaze-derived"))
    ap.add_argument("--engines", type=Path, default=Path("bench/config/local.engines.yaml"))
    ap.add_argument("--engine", action="append", default=[], metavar="NAME")
    ap.add_argument("--out", type=Path, default=Path("results"))
    ap.add_argument("--timeout", type=float, default=120.0)
    args = ap.parse_args()

    engines = load_engines(args.engines, args.engine)
    if not engines:
        raise SystemExit("no engines (check --engines / --engine)")
    args.out.mkdir(parents=True, exist_ok=True)

    all_results = {}
    for engine in engines:
        runner = FixtureRunner(engine, args.suite, timeout=args.timeout)
        n = len(runner.scenarios)
        print(f"Q10-Q19: {n} fixtures vs {engine.name} (fresh-engine-state per fixture)")
        t0 = time.perf_counter()
        with ProgressBoard([(engine.name, n)]) as board:
            records = runner.run_all(progress=lambda d, ph: board.advance(engine.name, d, ph))
            board.finish(engine.name)
        secs = time.perf_counter() - t0
        out = {"schema_version": "cqf-bench-result-v1",
               "engine": engine.name, "base_url": engine.base_url, "suite": "Q",
               "seconds": secs, "scenarios": records}
        (args.out / f"{engine.name}-fixtures.json").write_text(json.dumps(out, indent=2) + "\n")
        all_results[engine.name] = records

    print("\nFixture anchors Q10-Q19 (engine count vs the published first_population_count):")
    engines_n = list(all_results)
    fids = [r["id"] for r in next(iter(all_results.values()))]
    print(f"  {'fixture':8} {'Blaze':>6}  " + "  ".join(f"{e[:18]:>20}" for e in engines_n))
    npass = {e: 0 for e in engines_n}
    for fid in fids:
        cells, expected = [], None
        for e in engines_n:
            rec = next(r for r in all_results[e] if r["id"] == fid)
            expected = rec.get("expected_population")
            if rec.get("conformance") == "unsupported":
                cells.append(f"{'UNSUPPORTED':>20}")
            else:
                mark = "✓" if rec.get("passed") else "✗"
                npass[e] += 1 if rec.get("passed") else 0
                cells.append(f"{str(rec.get('engine_population')):>16} {mark}")
        exp_s = "—" if expected is None else f"{expected:>6}"
        print(f"  {fid:8} {exp_s}  " + "  ".join(cells))
    print("  " + "-" * 40)
    print(f"  {'reproduced':8} {'':>6}  " +
          "  ".join(f"{str(npass[e])+'/'+str(len(fids)):>20}" for e in engines_n))
    return 0 if all(npass[e] == len(fids) for e in engines_n) else 1


if __name__ == "__main__":
    raise SystemExit(main())
