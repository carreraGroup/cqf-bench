#!/usr/bin/env python3
"""cqf-bench build-pool — Synthea FHIR output → compact reference pool.

Normalizes a Synthea FHIR dir (one transaction Bundle per patient) into a compact,
patient-grouped NDJSON+zstd pool, then writes the fingerprint + answer key alongside it.
The pool is the seed the tiling expander scales up at load time.

Output:
    <out>/manifest.json                 # distribution manifest (pool_sha256, data, ...)
    <out>/data/pool-*.ndjson.zst        # normalized, patient-grouped resources
    <out>/fingerprint.json / .md        # statistical fingerprint + selectivity spectrum
    <out>/stats.parquet                 # code-prevalence sidecar (if pyarrow present)
    <out>/answer-key.json               # frozen tally oracle (seed queries)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench import answerkey, profiling, synthea  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="build_pool.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fhir-dir", type=Path, required=True, help="Synthea FHIR output dir")
    ap.add_argument("--out", type=Path, required=True, help="output pool directory")
    ap.add_argument("--format", dest="fmt", default="ndjson-zst",
                    choices=["ndjson", "ndjson-gz", "ndjson-zst"])
    ap.add_argument("--synthea-version", default="", help="recorded in the manifest for provenance")
    ap.add_argument("--generator-revision", default="",
                    help="immutable upstream generator commit (40-hex), for formal provenance")
    ap.add_argument("--seed", type=int, default=None, help="Synthea seed (provenance)")
    ap.add_argument("--region", default="", help="Synthea region/state (provenance)")
    ap.add_argument("--no-answer-key", action="store_true", help="skip answer-key tally")
    args = ap.parse_args()

    meta = {"generator": "synthea", "synthea_version": args.synthea_version,
            "generator_revision": args.generator_revision,
            "seed": args.seed, "region": args.region}

    t0 = time.perf_counter()
    manifest = synthea.compact_pool(args.fhir_dir, args.out, fmt=args.fmt,
                                    meta=meta)
    fp = profiling.profile(args.out, manifest)
    (args.out / "fingerprint.json").write_text(json.dumps(fp, indent=2) + "\n")
    (args.out / "fingerprint.md").write_text(profiling.render_md(fp))
    profiling.write_stats_sidecar(fp, args.out / "stats.parquet")
    if not args.no_answer_key:
        key = answerkey.tally(args.out, manifest)
        (args.out / "answer-key.json").write_text(json.dumps(key, indent=2) + "\n")
    secs = time.perf_counter() - t0

    mb = manifest["stored_bytes"] / 1e6
    print(f"pool: {manifest['scale']:,} patients, {manifest['total_resources']:,} resources "
          f"-> {args.out}  ({secs:.1f}s)")
    print(f"  stored {mb:.1f} MB (from {manifest['raw_bytes']/1e6:.0f} MB raw, "
          f"{manifest['raw_bytes']/max(1,manifest['stored_bytes']):.0f}x)  "
          f"pool_sha256 {manifest['pool_sha256'][:16]}")
    print(f"  fingerprint + stats + answer-key written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
