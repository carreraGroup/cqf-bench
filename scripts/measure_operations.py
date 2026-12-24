#!/usr/bin/env python3
"""Measure explicit operational workloads such as dataset ingest."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench import lifecycle, pools  # noqa: E402
from cqf_bench.loading import load_engines, make_adapter  # noqa: E402
from cqf_bench.operations import measure_ingest  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="measure_operations.py", description=__doc__)
    ap.add_argument("--workload", choices=["ingest"], default="ingest")
    ap.add_argument("--pool", required=True)
    ap.add_argument("--scale", type=int, required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--dataset-cache", type=Path, required=True)
    ap.add_argument("--engines", type=Path, default=Path("bench/config/local.engines.yaml"))
    ap.add_argument("--engine", action="append", default=[])
    ap.add_argument("--timeout", type=float, default=300.0)
    ap.add_argument("--fresh", action="store_true",
                    help="label this as fresh-ingest; target reset remains operator-controlled")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    pool_dir = pools.resolve_pool(args.pool)
    pool_manifest = json.loads((pool_dir / "manifest.json").read_text())
    dataset = lifecycle.materialize_cached(
        pool_dir, pool_manifest, scale=args.scale, seed=args.seed,
        cache_dir=args.dataset_cache,
    )
    engines = load_engines(args.engines, args.engine)
    if not engines:
        raise SystemExit("no engines selected")
    results = {
        "schema_version": "cqf-bench-operation-results-v1",
        "workload": args.workload,
        "dataset_id": dataset.manifest["dataset_id"],
        "fresh_requested": args.fresh,
        "fresh_reset_performed": False,
        "engines": [],
    }
    for engine in engines:
        adapter = make_adapter(engine, args.timeout)
        started = time.perf_counter()
        record = measure_ingest(adapter, dataset.path, dataset.manifest,
                                fresh_requested=args.fresh)
        record.update({"engine": engine.name, "adapter": engine.adapter,
                       "measurement_seconds": time.perf_counter() - started})
        results["engines"].append(record)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2) + "\n")
    print(f"wrote {len(engines)} ingest result(s) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
