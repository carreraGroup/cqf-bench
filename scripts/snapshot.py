#!/usr/bin/env python3
"""cqf-bench snapshot — list or delete saved engine states, or reset (unload) an engine.

Snapshots are created and restored by ``load.py --snapshot``.

    python scripts/snapshot.py list
    python scripts/snapshot.py reset --engine hapi-cqf-ruler-local   # erases its data volume
    python scripts/snapshot.py delete <name> [<name> ...]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench import snapshots  # noqa: E402
from cqf_bench.loading import load_engines  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="snapshot.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="list saved snapshots")
    reset = sub.add_parser("reset", help="erase an engine's data volume and restart it empty")
    reset.add_argument("--engine", action="append", required=True, metavar="NAME")
    reset.add_argument("--engines", type=Path, default=Path("bench/config/local.engines.yaml"))
    delete = sub.add_parser("delete", help="delete saved snapshots")
    delete.add_argument("name", nargs="+")
    args = ap.parse_args()

    try:
        if args.command == "list":
            for name in snapshots.list_snapshots():
                print(name)
        elif args.command == "reset":
            for engine in load_engines(args.engines, args.engine):
                snapshots.EngineSnapshots(engine).reset()
                print(f"{engine.name}: empty")
        else:
            for name in args.name:
                snapshots.delete_snapshot(name)
                print(f"deleted {name}")
    except snapshots.SnapshotError as exc:
        raise SystemExit(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
