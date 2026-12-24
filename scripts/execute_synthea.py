#!/usr/bin/env python3
"""cqf-bench execute (Synthea) — run the per-patient query set cross-engine.

Mirrors the single load interface: point at a reference pool + a scale, and the runner
addresses the exact patients the loader created (same pool/scale/seed), evaluates each query
per patient via Library/$evaluate, and checks every answer against the frozen tally oracle.

    python scripts/execute_synthea.py --pool bench/pools/tiny --scale 500 \
        --engines bench/config/local.engines.yaml

Correctness = differential: an engine passes a query only if it agrees with the tally on every
patient (so ≥2 engines agreeing with the tally agree with each other). Engines without
per-patient Library/$evaluate surface as UNSUPPORTED (a capability finding, not a failure).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench import expander, pools, querycatalog  # noqa: E402
from cqf_bench.execsynthea import SyntheaExecutor  # noqa: E402
from cqf_bench.loading import load_engines  # noqa: E402
from cqf_bench.progress import ProgressBoard  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="execute_synthea.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pool", required=True, help="reference pool dir OR registry tier (with manifest.json + answer-key.json)")
    ap.add_argument("--scale", type=int, required=True, help="target patient count (must match the load)")
    ap.add_argument("--seed", type=int, default=0, help="tiling seed (must match the load)")
    ap.add_argument("--answer-key", type=Path, default=None, help="answer key JSON (default <pool>/answer-key.json)")
    ap.add_argument("--engines", type=Path, default=Path("bench/config/local.engines.yaml"))
    ap.add_argument("--engine", action="append", default=[], metavar="NAME")
    ap.add_argument("--out", type=Path, default=Path("results"))
    ap.add_argument("--mode", choices=["per-patient", "measure"], default="per-patient",
                    help="per-patient Library/$evaluate (default) or population $evaluate-measure")
    ap.add_argument("--reset-cache", action="store_true",
                    help="reset each engine's compiled CQL caches before preload (if supported)")
    ap.add_argument("--artifact-state", type=Path, default=None,
                    help="directory for verified artifact install state (enables GET-before-PUT reuse)")
    ap.add_argument("--max-patients", type=int, default=None, help="cap patients (quick runs)")
    ap.add_argument("--timeout", type=float, default=120.0)
    args = ap.parse_args()

    pool_dir = pools.resolve_pool(args.pool)  # path or registry tier (fetches if hosted)
    pool_manifest = json.loads((pool_dir / "manifest.json").read_text())
    answer_key = json.loads((args.answer_key or (pool_dir / "answer-key.json")).read_text())
    args.out.mkdir(parents=True, exist_ok=True)
    catalog_dir = args.out / "querycatalog"
    querycatalog.write_query_catalog(catalog_dir)  # tiny: one Library + one ValueSet + binding

    engines = load_engines(args.engines, args.engine)
    if not engines:
        raise SystemExit("no engines to run (all disabled? check --engines / --engine)")

    k, max_pat = expander.resolve_tiles(pool_manifest["scale"], scale=args.scale)
    n_pat = min(k * pool_manifest["scale"], max_pat or 10**18)
    if args.max_patients is not None:
        n_pat = min(n_pat, args.max_patients)
    n_queries = len(querycatalog.queries())
    board_total = n_queries if args.mode == "measure" else n_pat * n_queries
    print(f"pool {pool_dir} × {k} tiles -> {n_pat:,} patients (seed {args.seed}); "
          f"{n_queries} queries; mode {args.mode}; engines: {', '.join(e.name for e in engines)}\n")

    all_results: dict[str, list[dict]] = {}
    for engine in engines:  # sequential: no cross-engine contention during timing
        ex = SyntheaExecutor(engine, pool_dir, pool_manifest, catalog_dir, answer_key,
                             scale=args.scale, seed=args.seed, timeout=args.timeout,
                             max_patients=args.max_patients,
                             artifact_state=(args.artifact_state / engine.name / "install.json"
                                             if args.artifact_state else None))
        if args.reset_cache:
            print(f"  {engine.name}: cache reset {'ok' if ex.reset_cache() else 'unsupported'}")
        ex.prepare()
        t0 = time.perf_counter()
        with ProgressBoard([(engine.name, board_total)]) as board:
            records = ex.run_all(progress=lambda d, ph: board.advance(engine.name, d, ph),
                                 mode=args.mode)
            board.finish(engine.name)
        secs = time.perf_counter() - t0
        out = {"schema_version": "cqf-bench-result-v1",
               "engine": engine.name, "adapter": engine.adapter, "base_url": engine.base_url,
               "pool_sha256": pool_manifest.get("pool_sha256"), "scale": n_pat,
               "patients": n_pat, "mode": args.mode, "seconds": secs,
               "artifact_set_id": ex.artifact_manifest["artifact_set_id"],
               "artifact_install": getattr(ex, "artifact_install_evidence", None),
               "scenarios": records}
        suffix = "-measure" if args.mode == "measure" else ""
        (args.out / f"{engine.name}{suffix}.json").write_text(json.dumps(out, indent=2) + "\n")
        all_results[engine.name] = records

    _print_differential(all_results, args.mode)
    return 0


def _print_differential(all_results: dict[str, list[dict]], mode: str) -> None:
    """Per query: expected population (tally) vs each engine, + agreement (and, for measure
    mode, whole-cohort throughput in patients/s — the Blaze-comparable metric)."""
    engines = list(all_results)
    qids = [r["id"] for r in next(iter(all_results.values()))]
    print(f"\ndifferential ({mode}); engine population vs tally; ✓ = agrees on every patient:")
    print(f"  {'query':6} {'expected':>9}  " + "  ".join(f"{e[:20]:>22}" for e in engines))
    for qid in qids:
        cells, expected = [], None
        for e in engines:
            rec = next(r for r in all_results[e] if r["id"] == qid)
            if rec.get("conformance") == "unsupported":
                cells.append(f"{'UNSUPPORTED':>22}")
                continue
            expected = rec.get("expected_population")
            mark = "✓" if rec.get("passed") else "✗"
            pps = rec.get("patients_per_second")
            extra = f" @{pps:,}/s" if pps else ""
            cells.append(f"{str(rec.get('engine_population')):>8} {mark}{extra:>13}")
        exp_s = "—" if expected is None else f"{expected:>9}"
        print(f"  {qid:6} {exp_s}  " + "  ".join(cells))


if __name__ == "__main__":
    raise SystemExit(main())
