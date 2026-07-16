#!/usr/bin/env python3
"""cqf-bench profile — statistical fingerprint of a Synthea pool.

Reads a compact pool (built by build_pool.py) and prints/writes its fingerprint: resource
mix, demographics, temporal span, per-type code frequency with **patient-level prevalence**
and skew, and numeric Observation value distributions (the value-predicate selectivity).

Output (to --out, default alongside the pool):
    fingerprint.json / fingerprint.md
    stats.parquet   (if pyarrow present)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench import profiling  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="profile.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pool", type=Path, required=True, help="pool directory (with manifest.json)")
    ap.add_argument("--out", type=Path, default=None, help="output dir (default: the pool dir)")
    ap.add_argument("--top", type=int, default=25, help="codes per type in the fingerprint")
    args = ap.parse_args()

    out = args.out or args.pool
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((args.pool / "manifest.json").read_text())
    fp = profiling.profile(args.pool, manifest, top=args.top)
    (out / "fingerprint.json").write_text(json.dumps(fp, indent=2) + "\n")
    md = profiling.render_md(fp)
    (out / "fingerprint.md").write_text(md)
    wrote_parquet = profiling.write_stats_sidecar(fp, out / "stats.parquet")
    print(md)
    print(f"\n[written: {out}/fingerprint.json, fingerprint.md"
          f"{', stats.parquet' if wrote_parquet else ''}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
