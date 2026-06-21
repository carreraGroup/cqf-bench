#!/usr/bin/env python3
"""cqf-bench generate — materialize the shared corpus substrate.

Step 1 of the generate / load / execute pipeline. Produces a deterministic,
compact, materialized corpus from the design in
docs/DESIGN_CORPUS_AND_TESTS.md. There is no --selectivity knob: selectivity is
fixed by data design and sampled by each scenario's predicate (two axes, both
banded 20/50/80). See `cqf_bench.corpus`.

Output (corpus-v1):
    <out>/manifest.json
    <out>/data/patients-*.ndjson[.gz|.zst]   # resident substrate

Per-scenario expected/ and inline/ artifacts are produced by the scenario
catalog step (not yet wired here).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench import catalog  # noqa: E402
from cqf_bench.corpus import CorpusSpec, write_corpus  # noqa: E402
from cqf_bench.progress import ProgressBoard  # noqa: E402


def parse_mix(text: str) -> tuple[float, float, float]:
    parts = [float(x) for x in text.split(",")]
    if len(parts) != 3:
        raise argparse.ArgumentTypeError("population-mix needs 3 comma-separated values, e.g. 20,50,80")
    vals = [p / 100.0 if p > 1 else p for p in parts]  # accept 20,50,80 or 0.2,0.5,0.8
    if not (0 < vals[0] <= vals[1] <= vals[2] <= 1):
        raise argparse.ArgumentTypeError("population-mix must be ascending within (0,1], e.g. 20,50,80")
    return (vals[0], vals[1], vals[2])


def fmt_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}PB"


def main() -> int:
    ap = argparse.ArgumentParser(prog="generate.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True, help="output corpus directory")
    ap.add_argument("--scale", type=int, required=True, help="patient count (the only size axis)")
    ap.add_argument("--density", type=int, default=100, help="conditions per patient (default 100)")
    ap.add_argument("--population-mix", type=parse_mix, default=(0.2, 0.5, 0.8),
                    metavar="L,M,H", help="cohort qualifier cut points (default 20,50,80)")
    var = ap.add_mutually_exclusive_group()
    var.add_argument("--variation", dest="variation", action="store_true", default=True,
                     help="selectivity-invariant per-patient variation (default on)")
    var.add_argument("--no-variation", dest="variation", action="store_false")
    ap.add_argument("--seed", type=int, default=0, help="variation seed (reproducible corpus)")
    ap.add_argument("--shard-size", type=int, default=50_000, help="patients per data shard")
    ap.add_argument("--format", dest="fmt", default="ndjson-zst",
                    choices=["ndjson", "ndjson-gz", "ndjson-zst"],
                    help="materialized output format (default ndjson-zst; falls back to gz if zstd missing)")
    args = ap.parse_args()

    spec = CorpusSpec(
        scale=args.scale, density=args.density, population_mix=args.population_mix,
        variation=args.variation, seed=args.seed, shard_size=args.shard_size, fmt=args.fmt,
    )

    t0 = time.perf_counter()
    with ProgressBoard([("generate", spec.scale)]) as board:
        manifest = write_corpus(args.out, spec,
                                progress=lambda n: board.advance("generate", n, "materializing"))
        board.finish("generate")
    # Emit the execute-ready scenario catalog (valuesets, libraries, expected,
    # inline-data) and record it in the manifest.
    cat = catalog.write_catalog(args.out, spec)
    manifest["scenarios"] = cat["scenarios"]
    manifest["catalog"] = {
        "valuesets": cat["valuesets"],
        "libraries": cat["libraries"],
        "expected_dir": cat["expected_dir"],
        "inline_data_dir": cat["inline_data_dir"],
        "scenario_count": len(cat["scenarios"]),
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    secs = time.perf_counter() - t0

    pop = manifest["population"]["archetypes"]
    print(f"generated {args.scale:,} patients -> {args.out}  ({secs:.1f}s)")
    print(f"  layout {manifest['layout']}  rules_hash {manifest['rules_hash']}  format {manifest['format']}")
    print(f"  density {args.density}  mix {args.population_mix}  variation {args.variation}  seed {args.seed}")
    print(f"  resources/patient {manifest['resources_per_patient']}  "
          f"raw {fmt_bytes(manifest['raw_bytes'])}  stored {fmt_bytes(manifest['stored_bytes'])}  "
          f"({manifest['raw_bytes']/max(1,manifest['stored_bytes']):.0f}x)")
    print(f"  archetypes {pop}")
    q = manifest["population"]
    print(f"  qualify VS_Low/Med/High {q['qualify_vs_low']:,}/{q['qualify_vs_med']:,}/{q['qualify_vs_high']:,}"
          f"  non-qualifiers {q['non_qualifiers']:,}")
    print(f"  shards: {len(manifest['shards'])}")
    c = manifest["catalog"]
    print(f"  catalog: {c['scenario_count']} scenarios, {len(c['libraries'])} libraries, "
          f"{len(c['valuesets'])} valuesets  (expected/ + inline-data/ emitted)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
