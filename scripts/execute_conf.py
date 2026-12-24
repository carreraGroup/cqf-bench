#!/usr/bin/env python3
"""cqf-bench execute-conf — probe an engine's CQF/Clinical-Reasoning REST conformance.

Runs the CONF### suite (endpoint conformance, not CQL capability): one request per probe,
classified by HTTP status into success / unsupported / warning / fail. UNSUPPORTED counts as a
pass (a clean decline is informative). Writes `results/<engine>-conf.json`, rendered by report.py.

    python scripts/execute_conf.py --engine hapi-cqf-ruler-local
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cqf_bench.execconf import ConfRunner  # noqa: E402
from cqf_bench.loading import load_engines  # noqa: E402
from cqf_bench.progress import ProgressBoard  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(prog="execute_conf.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", type=Path, default=Path("bench/scenarios/tpcqf"))
    ap.add_argument("--engines", type=Path, default=Path("bench/config/local.engines.yaml"))
    ap.add_argument("--engine", action="append", default=[], metavar="NAME")
    ap.add_argument("--patient-id", default="p1", help="value substituted for {patient_id} in probes")
    ap.add_argument("--out", type=Path, default=Path("results"))
    ap.add_argument("--timeout", type=float, default=30.0)
    args = ap.parse_args()

    engines = load_engines(args.engines, args.engine)
    if not engines:
        raise SystemExit("no engines (check --engines / --engine)")
    args.out.mkdir(parents=True, exist_ok=True)

    for engine in engines:
        runner = ConfRunner(engine, args.suite, patient_id=args.patient_id, timeout=args.timeout)
        n = len(runner.scenarios)
        t0 = time.perf_counter()
        with ProgressBoard([(engine.name, n)]) as board:
            records = runner.run_all(progress=lambda d, ph: board.advance(engine.name, d, ph))
            board.finish(engine.name)
        secs = time.perf_counter() - t0
        buckets = {}
        for r in records:
            buckets[r["conformance"]] = buckets.get(r["conformance"], 0) + 1
        out = {"schema_version": "cqf-bench-result-v1",
               "engine": engine.name, "base_url": engine.base_url, "suite": "CONF",
               "seconds": secs, "scenarios": records}
        (args.out / f"{engine.name}-conf.json").write_text(json.dumps(out, indent=2) + "\n")
        passed = sum(1 for r in records if r["passed"])
        print(f"{engine.name}: {passed}/{n} conformant  {buckets}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
