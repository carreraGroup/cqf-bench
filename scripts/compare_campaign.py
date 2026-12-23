#!/usr/bin/env python3
"""Compare plan results into an engine-neutral campaign evidence document."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench import campaign, profiles  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="compare_campaign.py", description=__doc__)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--profile", type=Path)
    ap.add_argument("--hardware-label")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    plan = json.loads(args.plan.read_text())
    results = json.loads(args.results.read_text())
    profile = profiles.load(args.profile) if args.profile else None
    output = campaign.compare(plan, results, profile=profile,
                              hardware_label=args.hardware_label)
    campaign.write(args.out, output)
    print(f"wrote campaign {output['plan_id'][:16]} comparable={output['comparable']} -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
