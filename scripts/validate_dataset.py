#!/usr/bin/env python3
"""Validate a CQF Bench dataset manifest, provenance, counts, and references."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench.dataset_hardening import validate_pool  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="validate_dataset.py", description=__doc__)
    ap.add_argument("--pool", type=Path, required=True)
    ap.add_argument("--formal", action="store_true",
                    help="require an immutable generator revision")
    args = ap.parse_args()
    result = validate_pool(args.pool, formal=args.formal)
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
