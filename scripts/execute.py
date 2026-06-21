#!/usr/bin/env python3
"""cqf-bench execute — run the scenario suite against engine(s) and record results.

Step 3 of generate / load / execute. Engines run SEQUENTIALLY (one finishes its
whole suite before the next starts) because execute measures latency and engines
must not contend. Writes a results JSON per engine; render with report.py.

Selection (--select, comma-separated, default all):
    all | conf | cap | preload | inline | <family e.g. CAP02> | <id e.g. CAP02-H-P>
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench.executing import (  # noqa: E402
    EngineExecutor, load_conf_scenarios, select_conf, select_scenarios, total_requests,
)
from cqf_bench.loading import load_engines  # noqa: E402
from cqf_bench.progress import ProgressBoard  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="execute.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", type=Path, required=True, help="corpus dir from generate.py")
    ap.add_argument("--engines", type=Path, default=Path("bench/config/local.engines.yaml"))
    ap.add_argument("--engine", action="append", default=[], metavar="NAME",
                    help="run only this engine (repeatable)")
    ap.add_argument("--select", default="all",
                    help="scenario selection (comma-separated): all|conf|cap|preload|inline|<family>|<id>")
    ap.add_argument("--suite", type=Path, default=Path("bench/scenarios/tpcqf"),
                    help="folder with CONF conformance scenarios (default bench/scenarios/tpcqf)")
    ap.add_argument("--out", type=Path, default=Path("results"), help="results output dir")
    ap.add_argument("--max-patients", type=int, default=None,
                    help="cap patients per scenario (for quick/small runs)")
    ap.add_argument("--timeout", type=float, default=60.0)
    args = ap.parse_args()

    manifest = json.loads((args.corpus / "manifest.json").read_text())
    selectors = [s.strip() for s in args.select.split(",")]
    scenarios = select_scenarios(manifest.get("scenarios", []), selectors)
    confs = select_conf(load_conf_scenarios(args.suite) if args.suite.is_dir() else [], selectors)
    if not scenarios and not confs:
        raise SystemExit(f"no scenarios matched --select {args.select!r}")
    engines = load_engines(args.engines, args.engine)
    if not engines:
        raise SystemExit("no engines selected (all disabled? check --engines / --engine)")

    scale = manifest["scale"]
    n = min(scale, args.max_patients) if args.max_patients else scale
    per_engine_reqs = total_requests(scenarios, n) + len(confs)
    args.out.mkdir(parents=True, exist_ok=True)

    print(f"corpus {args.corpus}  scale {scale:,}  patients/scenario {n:,}  rules_hash {manifest['rules_hash']}")
    print(f"executing {len(scenarios)} CAP x {n:,} + {len(confs)} CONF = {per_engine_reqs:,} requests/engine "
          f"against {len(engines)} engine(s) sequentially: {', '.join(e.name for e in engines)}\n")

    results: dict[str, dict] = {}
    with ProgressBoard([(e.name, per_engine_reqs) for e in engines]) as board:
        for engine in engines:  # SEQUENTIAL — no engine contention during timing
            t0 = time.perf_counter()
            adv = lambda d, ph: board.advance(engine.name, d, ph)  # noqa: E731
            try:
                ex = EngineExecutor(engine, manifest, args.corpus, timeout=args.timeout, max_patients=n)
                if scenarios:
                    board.advance(engine.name, 0, "preloading")
                    ex.preload()
                scen_results = [ex.run_scenario(sc, adv) for sc in scenarios]
                conf_results = [ex.run_conf(c, adv) for c in confs]
                board.finish(engine.name)
                results[engine.name] = {
                    "engine": engine.name, "adapter": engine.adapter, "base_url": engine.base_url,
                    "rules_hash": manifest["rules_hash"], "scale": scale, "patients": n,
                    "select": args.select, "seconds": time.perf_counter() - t0,
                    "scenarios": scen_results + conf_results,
                }
                out_file = args.out / f"{engine.name}.json"
                out_file.write_text(json.dumps(results[engine.name], indent=2) + "\n")
            except Exception as e:  # noqa: BLE001
                board.fail(engine.name, str(e))
                results[engine.name] = {"engine": engine.name, "error": str(e)}

    print("\nsummary (correctness / latency):")
    rc = 0
    for engine in engines:
        r = results[engine.name]
        if "error" in r:
            rc = 1
            print(f"  FAIL  {engine.name:24s} {r['error']}")
            continue
        passed = sum(1 for s in r["scenarios"] if s["passed"])
        total = len(r["scenarios"])
        p50 = sorted(s["latency_ms"]["p50"] for s in r["scenarios"])
        med = p50[len(p50) // 2] if p50 else 0
        if passed < total:
            rc = 1
        flag = "OK  " if passed == total else "WARN"
        print(f"  {flag}  {engine.name:24s} {passed}/{total} scenarios correct  "
              f"median p50 {med:.1f}ms  ({r['seconds']:.1f}s)  -> {args.out / (engine.name + '.json')}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
