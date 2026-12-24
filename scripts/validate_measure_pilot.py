#!/usr/bin/env python3
"""Validate a supplied FHIR measure pilot package without downloading content."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench.measure_pilot import validate_package  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="validate_measure_pilot.py", description=__doc__)
    ap.add_argument("--package", type=Path, required=True)
    args = ap.parse_args()
    result = validate_package(args.package)
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
