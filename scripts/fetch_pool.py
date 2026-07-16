#!/usr/bin/env python3
"""cqf-bench fetch-pool — resolve a reference-pool tier to a local directory.

Lists the registry, or resolves a tier (downloading + sha256-verifying + caching a hosted
tier on first use). Prints the resolved pool directory, which you pass to `--pool`:

    python scripts/fetch_pool.py --list
    python scripts/load.py --pool "$(python scripts/fetch_pool.py --tier standard)" --scale 10000
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench import pools  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="fetch_pool.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tier", help="pool tier to resolve (e.g. tiny / standard / blaze)")
    ap.add_argument("--registry", type=Path, default=pools.DEFAULT_REGISTRY)
    ap.add_argument("--cache-dir", type=Path, default=pools.DEFAULT_CACHE)
    ap.add_argument("--list", action="store_true", help="list registry tiers")
    args = ap.parse_args()

    if args.list or not args.tier:
        reg = pools.load_registry(args.registry)
        print(f"{'tier':10} {'patients':>9} {'size':>8}  status")
        for name, e in (reg.get("pools") or {}).items():
            if e.get("location") == "git":
                status = f"in-repo ({e.get('path')})"
            elif e.get("published"):
                status = "published"
            else:
                status = "unpublished (see registry.yaml)"
            print(f"{name:10} {e.get('patients', '?'):>9} {str(e.get('stored_mb', '?'))+'MB':>8}  {status}")
        return 0

    print(pools.resolve_pool(args.tier, registry_path=args.registry, cache_dir=args.cache_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
