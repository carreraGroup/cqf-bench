#!/usr/bin/env python3
"""Build a validated, deterministic CQF Bench run plan."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench.scenarios import build_plan, load_catalog, write_plan  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="plan.py", description=__doc__)
    ap.add_argument("--suite", type=Path, action="append", required=True,
                    help="suite directory; repeat to combine Q/CONF/fixture suites")
    ap.add_argument("--engine", action="append", required=True, metavar="NAME")
    ap.add_argument("--workload", default="patient")
    ap.add_argument("--dataset-id")
    ap.add_argument("--artifact-set-id")
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--repetitions", type=int, default=1)
    ap.add_argument("--warmups", type=int, default=0)
    ap.add_argument("--cache-state", default="declared-by-plan")
    ap.add_argument("--isolation", default="declared-by-scenario")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    scenarios = load_catalog(args.suite)
    plan = build_plan(
        scenarios, engines=args.engine, workload=args.workload,
        dataset_id=args.dataset_id, artifact_set_id=args.artifact_set_id,
        timeout_seconds=args.timeout, repetitions=args.repetitions,
        warmups=args.warmups, cache_state=args.cache_state,
        isolation=args.isolation,
    )
    write_plan(args.out, plan)
    print(f"wrote {plan['plan_id'][:16]}: {len(scenarios)} scenarios, "
          f"{len(args.engine)} engine(s) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
