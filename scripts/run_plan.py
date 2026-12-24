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
from cqf_bench import lifecycle, pools, querycatalog  # noqa: E402
from cqf_bench.capabilities import discover  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="run_plan.py", description=__doc__)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--engines", type=Path, default=Path("bench/config/local.engines.yaml"))
    ap.add_argument("--engine", action="append", default=[],
                    help="run only this engine from the plan (repeatable; default: all of them)")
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
    unplanned = set(args.engine) - set(plan["engines"])
    if unplanned:
        raise SystemExit(f"not in the plan: {', '.join(sorted(unplanned))}")
    timeout = float(plan["protocol"]["timeout_seconds"])
    engines = load_engines(args.engines, args.engine or plan["engines"])
    if not engines:
        raise SystemExit("no engines selected")
    core_context = None
    if any(s.get("kind") == "core-performance" for s in plan.get("scenarios", [])):
        if not args.pool or not args.scale:
            raise SystemExit("core-performance plans require --pool and --scale")
        pool_dir = pools.resolve_pool(args.pool)
        pool_manifest = json.loads((pool_dir / "manifest.json").read_text())
        catalog_dir = args.out.parent / "querycatalog"
        catalog = querycatalog.write_query_catalog(catalog_dir)  # always from the current code
        planned = plan.get("workload")
        if args.mode and planned in ("patient", "population") and args.mode != planned:
            raise SystemExit(f"--mode {args.mode} conflicts with the plan's workload {planned}")
        mode = "measure" if (args.mode or planned) == "population" else "per-patient"
        dataset_id, _ = lifecycle.dataset_identity(pool_manifest, scale=args.scale, seed=args.seed)
        for label, want, got in (("dataset", plan.get("dataset_id"), dataset_id),
                                 ("artifact set", plan.get("artifact_set_id"),
                                  catalog["artifact_set_id"])):
            if want and want != got:
                raise SystemExit(f"plan expects {label} {want[:16]}, but this run would use "
                                 f"{got[:16]}; rebuild the plan or fix --pool/--scale/--seed")
        core_context = {
            "pool_dir": pool_dir, "pool_manifest": pool_manifest,
            "catalog_dir": catalog_dir, "dataset_id": dataset_id,
            "artifact_set_id": catalog["artifact_set_id"],
            "pool_sha256": pool_manifest.get("pool_sha256"),
            "answer_key": json.loads((pool_dir / "answer-key.json").read_text()),
            "scale": args.scale, "seed": args.seed, "mode": mode,
            "artifact_state": ({e.name: args.artifact_state / e.name / "install.json"
                                for e in engines} if args.artifact_state else {}),
        }
    capabilities = None if args.no_discover else {
        engine.name: discover(engine, timeout=timeout) for engine in engines
    }
    results = execute_plan(plan, engines, timeout=timeout, core_context=core_context,
                           capabilities=capabilities)
    write_plan_results(args.out, results)
    n = sum(len(e["scenarios"]) for e in results["engines"])
    print(f"executed plan {plan['plan_id'][:16]}: {n} engine-scenarios -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
