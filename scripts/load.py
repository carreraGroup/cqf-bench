#!/usr/bin/env python3
"""cqf-bench load — stream a corpus into one or more engines (one command).

Step 2 of generate / load / execute. No Docker, no container management: each engine is a
`base_url` (local or remote) from the engines YAML. By default loads all *enabled* engines
concurrently; narrow with --engine or serialize with --sequential.

Two ways to say what to load — pick one:

  * ``--pool <dir> --scale N``  (recommended) — take a shipped Synthea reference pool and
    *generate N patients at load time* by deterministic tiling, streamed straight into the
    engine. No Synthea run, no intermediate files, no extra scripts.
  * ``--corpus <dir>`` — load an already-materialized corpus directory.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench import expander, lifecycle, pools, snapshots  # noqa: E402
from cqf_bench.loading import load_engines, make_adapter, total_resources  # noqa: E402
from cqf_bench.progress import ProgressBoard  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="load.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--pool", help="reference pool dir OR registry tier (tiny/standard/blaze); "
                                    "tiled to --scale at load time")
    src.add_argument("--corpus", type=Path, help="already-materialized corpus dir (from expand)")
    ap.add_argument("--scale", type=int, help="target patient count (with --pool)")
    ap.add_argument("--seed", type=int, default=0, help="tiling seed (reproducible ids; with --pool)")
    ap.add_argument("--dataset-cache", type=Path, default=None,
                    help="materialize/reuse a verified dataset cache before loading (with --pool)")
    ap.add_argument("--target-state", type=Path, default=None,
                    help="directory for prepared-target manifests (requires --dataset-cache)")
    ap.add_argument("--reuse-prepared", action="store_true",
                    help="skip ingestion only when a matching verified target manifest exists")
    ap.add_argument("--snapshot", action="store_true",
                    help="restore this dataset from a saved engine snapshot, or erase the engine's "
                         "data volume, load and save one (with --pool; needs a snapshot block)")
    ap.add_argument("--engines", type=Path, default=Path("bench/config/local.engines.yaml"),
                    help="engines YAML (default bench/config/local.engines.yaml)")
    ap.add_argument("--engine", action="append", default=[], metavar="NAME",
                    help="load only this engine (repeatable); overrides enabled/disabled")
    ap.add_argument("--sequential", action="store_true", help="load engines one at a time")
    ap.add_argument("--timeout", type=float, default=300.0, help="per-request timeout seconds")
    args = ap.parse_args()

    if args.snapshot:
        if args.pool is None:
            ap.error("--snapshot requires --pool")
        if args.target_state is not None or args.reuse_prepared:
            ap.error("--snapshot replaces --target-state and --reuse-prepared")
        if args.dataset_cache is None:
            args.dataset_cache = Path.home() / ".cache" / "cqf-bench" / "datasets"

    # Resolve the corpus source: streamed tiling from a pool, or a materialized dir.
    line_source = None
    if args.pool is not None:
        if args.scale is None:
            ap.error("--pool requires --scale N (the patient count to generate)")
        pool_dir = pools.resolve_pool(args.pool)  # path or registry tier (fetches if hosted)
        pool_manifest = json.loads((pool_dir / "manifest.json").read_text())
        if args.dataset_cache is not None:
            artifact = lifecycle.materialize_cached(
                pool_dir, pool_manifest, scale=args.scale, seed=args.seed,
                cache_dir=args.dataset_cache,
            )
            corpus_dir = artifact.path
            manifest = artifact.manifest
            src_desc = (f"dataset {artifact.manifest['dataset_id'][:16]} "
                        f"({'cache hit' if artifact.cache_hit else 'materialized'}) -> "
                        f"{manifest['scale']:,} patients")
        else:
            k, max_pat = expander.resolve_tiles(pool_manifest["scale"], scale=args.scale)
            manifest = expander.expanded_manifest(pool_manifest, k, max_pat, args.seed)
            corpus_dir = pool_dir
            line_source = lambda: expander.iter_expanded_lines(  # noqa: E731
                pool_dir, pool_manifest, k, args.seed, max_pat)
            src_desc = (f"pool {pool_dir} × {k} tiles -> {manifest['scale']:,} patients "
                        f"(seed {args.seed}, streamed)")
    else:
        manifest = json.loads((args.corpus / "manifest.json").read_text())
        corpus_dir = args.corpus
        src_desc = f"corpus {args.corpus}  scale {manifest['scale']:,}"

    if args.reuse_prepared and args.target_state is None:
        ap.error("--reuse-prepared requires --target-state")
    if args.target_state is not None and not manifest.get("dataset_id"):
        raise SystemExit("--target-state requires --dataset-cache so the dataset identity is explicit")

    engines = load_engines(args.engines, args.engine)
    if not engines:
        raise SystemExit("no engines to load (all disabled? check --engines / --engine)")

    total = total_resources(manifest)
    prov = (manifest.get("pool_sha256") or "")[:16]
    print(f"{src_desc}  ~{total:,} resources  layout {manifest.get('layout')} {prov}")
    print(f"loading {len(engines)} engine(s): {', '.join(e.name + ' [' + e.load_mode() + ']' for e in engines)}"
          f"{' sequentially' if args.sequential else ' concurrently'}\n")

    results: dict[str, dict] = {}

    def target_inputs(engine):
        if not engine.storage_identity:
            raise RuntimeError(
                f"engine {engine.name} has no storage_identity; configure an owned target before "
                "using --target-state"
            )
        config = engine.target_config or {
            "adapter": engine.adapter,
            "fhir_base_path": engine.fhir_base_path,
            "data_base_path": engine.data_base_path,
            "cqf_base_path": engine.cqf_base_path,
            "load": engine.load,
        }
        target_id, _ = lifecycle.target_identity(
            dataset_id=manifest["dataset_id"], engine=engine.name,
            engine_version=engine.version, config=config,
            storage_identity=engine.storage_identity,
        )
        return target_id, config

    def run(engine, board: ProgressBoard) -> None:
        t0 = time.perf_counter()
        try:
            adapter = make_adapter(engine, args.timeout, line_source)
            if args.snapshot:
                stats = snapshots.prepare(engine, adapter, corpus_dir, manifest,
                                          lambda d, ph: board.advance(engine.name, d, ph))
                board.finish(engine.name)
                results[engine.name] = {"ok": True, "secs": time.perf_counter() - t0, **stats}
                return
            target_id = None
            target_config = None
            target_dir = None
            if args.target_state is not None:
                target_id, target_config = target_inputs(engine)
                target_dir = args.target_state / target_id
                if args.reuse_prepared:
                    prepared = lifecycle.validate_prepared_target(
                        target_dir, dataset_id=manifest["dataset_id"], engine=engine.name,
                        engine_version=engine.version, config=target_config,
                        storage_identity=engine.storage_identity,
                    )
                    live_verification = adapter.validate(corpus_dir, manifest)
                    if not live_verification.get("verified", False):
                        raise RuntimeError(
                            f"prepared target {target_id[:16]} failed live validation: "
                            f"{live_verification.get('reason', 'unverified')}"
                        )
                    lifecycle.record_prepared_target(
                        target_dir, dataset=manifest, engine=engine.name,
                        engine_version=engine.version, config=target_config,
                        storage_identity=engine.storage_identity,
                        verification=live_verification,
                        evidence={"reuse_validation": True},
                    )
                    board.finish(engine.name)
                    results[engine.name] = {
                        "ok": True, "reused": True, "secs": 0.0,
                        "target_id": prepared["target_id"],
                    }
                    return

            stats = adapter.prepare(corpus_dir, manifest,
                                    lambda d, ph: board.advance(engine.name, d, ph))
            verification = adapter.validate(corpus_dir, manifest)
            if target_dir is not None:
                lifecycle.record_prepared_target(
                    target_dir, dataset=manifest, engine=engine.name,
                    engine_version=engine.version, config=target_config,
                    storage_identity=engine.storage_identity,
                    verification=verification, evidence={"prepare": stats},
                )
            board.finish(engine.name)
            results[engine.name] = {
                "ok": True, "secs": time.perf_counter() - t0,
                "target_id": target_id, "verification": verification, **stats,
            }
        except Exception as e:  # noqa: BLE001
            board.fail(engine.name, str(e))
            results[engine.name] = {"ok": False, "secs": time.perf_counter() - t0, "error": str(e)}

    with ProgressBoard([(e.name, total) for e in engines]) as board:
        if args.sequential:
            for e in engines:
                run(e, board)
        else:
            with ThreadPoolExecutor(max_workers=len(engines)) as ex:
                list(ex.map(lambda e: run(e, board), engines))

    print("\nsummary:")
    rc = 0
    for e in engines:
        r = results[e.name]
        if r["ok"]:
            if r.get("reused"):
                how = f"restored snapshot in {r['secs']:.1f}s," if args.snapshot else "verified"
                print(f"  REUSE {e.name:24s} {how} prepared target {r['target_id'][:16]}")
            else:
                rate = r.get("resources", 0) / r["secs"] if r["secs"] else 0
                verified = (r.get("verification") or {}).get("verified", False)
                note = " verified" if verified else " unverified"
                print(f"  OK    {e.name:24s} {r.get('resources', 0):>10,} resources in "
                      f"{r['secs']:6.1f}s ({rate:,.0f}/s){note}")
        else:
            rc = 1
            print(f"  FAIL  {e.name:24s} {r['error']}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
