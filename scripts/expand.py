#!/usr/bin/env python3
"""cqf-bench expand — tile a reference pool up to a target patient count.

Materializes a k_tiles× expanded corpus (patient-grouped NDJSON shards) + a
loader-compatible manifest, so the existing `scripts/load.py` ingests it unchanged.
For very large targets prefer streaming the expander straight into the loader (future);
this path lands the expanded corpus on disk.

    <out>/manifest.json            # scale = k_tiles * pool_scale, total_resources, shards
    <out>/data/patients-*.ndjson.zst
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench import expander  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="expand.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pool", type=Path, required=True, help="pool directory (with manifest.json)")
    ap.add_argument("--out", type=Path, required=True, help="output corpus directory")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--tiles", type=int, help="number of tiles (each = one pool copy)")
    g.add_argument("--patients", type=int, help="target patient count (rounds up to whole tiles)")
    ap.add_argument("--seed", type=int, default=0, help="tiling seed (reproducible ids)")
    ap.add_argument("--format", dest="fmt", default="ndjson-zst",
                    choices=["ndjson", "ndjson-gz", "ndjson-zst"])
    ap.add_argument("--shard-size", type=int, default=50_000, help="patients per shard")
    args = ap.parse_args()

    pool_manifest = json.loads((args.pool / "manifest.json").read_text())
    pool_scale = pool_manifest["scale"]
    k = args.tiles if args.tiles else -(-args.patients // pool_scale)  # ceil-div
    if k < 1:
        ap.error("target must be >= 1 tile")

    t0 = time.perf_counter()
    manifest = expander.write_expanded_corpus(
        args.pool, pool_manifest, args.out, k, seed=args.seed,
        fmt=args.fmt, shard_patients=args.shard_size,
    )
    secs = time.perf_counter() - t0
    print(f"expanded {pool_scale:,} × {k} tiles -> {manifest['scale']:,} patients, "
          f"{manifest['total_resources']:,} resources  ({secs:.1f}s)")
    print(f"  {args.out}  stored {manifest['stored_bytes']/1e6:.1f} MB  shards {len(manifest['shards'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
