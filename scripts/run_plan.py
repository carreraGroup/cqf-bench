#!/usr/bin/env python3
"""Execute a CQF Bench run plan using native scenario runners."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench.loading import load_engines  # noqa: E402
from cqf_bench.planrunner import execute_plan, write_plan_results  # noqa: E402
from cqf_bench import pools, querycatalog  # noqa: E402
from cqf_bench.capabilities import discover  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="run_plan.py", description=__doc__)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--engines", type=Path, default=Path("bench/config/local.engines.yaml"))
    ap.add_argument("--engine", action="append", default=[])
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--pool", help="pool directory or registry tier for core-performance Q scenarios")
    ap.add_argument("--scale", type=int, help="patient scale for core-performance Q scenarios")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--mode", choices=["patient", "population"], default=None)
    ap.add_argument("--artifact-state", type=Path, default=None)
    ap.add_argument("--no-discover", action="store_true",
                    help="skip capability discovery; unknown capabilities remain applicable")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    plan = json.loads(args.plan.read_text())
    engines = load_engines(args.engines, args.engine)
    if not engines:
        raise SystemExit("no engines selected")
    core_context = None
    if any(s.get("kind") == "core-performance" for s in plan.get("scenarios", [])):
        if not args.pool or not args.scale:
            raise SystemExit("core-performance plans require --pool and --scale")
        pool_dir = pools.resolve_pool(args.pool)
        pool_manifest = json.loads((pool_dir / "manifest.json").read_text())
        catalog_dir = args.out.parent / "querycatalog"
        if not (catalog_dir / "artifact-manifest.json").exists():
            querycatalog.write_query_catalog(catalog_dir)
        mode = "measure" if (args.mode or plan.get("workload")) == "population" else "per-patient"
        core_context = {
            "pool_dir": pool_dir, "pool_manifest": pool_manifest,
            "catalog_dir": catalog_dir,
            "answer_key": json.loads((pool_dir / "answer-key.json").read_text()),
            "scale": args.scale, "seed": args.seed, "mode": mode,
            "artifact_state": ({e.name: args.artifact_state / e.name / "install.json"
                                for e in engines} if args.artifact_state else {}),
        }
    capabilities = None if args.no_discover else {
        engine.name: discover(engine, timeout=args.timeout) for engine in engines
    }
    results = execute_plan(plan, engines, timeout=args.timeout, core_context=core_context,
                           capabilities=capabilities)
    write_plan_results(args.out, results)
    n = sum(len(e["scenarios"]) for e in results["engines"])
    print(f"executed plan {plan['plan_id'][:16]}: {n} engine-scenarios -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
