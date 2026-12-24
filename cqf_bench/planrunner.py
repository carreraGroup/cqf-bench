"""Execute validated plans through existing native scenario runners."""
from __future__ import annotations

import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from .execconf import ConfRunner
from .execfixtures import FixtureRunner
from .loading import EngineConfig
from .execsynthea import SyntheaExecutor
from .status import NOT_RUN
from .protocol import summarize
from .capabilities import missing as missing_capabilities
from .status import UNSUPPORTED


_EXECUTED_FIELDS = ("dataset_id", "artifact_set_id", "pool_sha256", "scale", "seed", "mode",
                    "max_patients")


def execute_plan(plan: dict[str, Any], engines: list[EngineConfig], *, timeout: float = 120.0,
                 core_context: dict[str, Any] | None = None,
                 capabilities: dict[str, dict] | None = None) -> dict:
    """Run supported plan groups without forcing unlike APIs into one adapter.

    CONF and Blaze-derived Q scenarios use their existing native runners. Other
    scenario kinds are retained as ``NOT_RUN`` with an explicit reason until a
    corresponding adapter is registered.
    """
    grouped: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for scenario in plan.get("scenarios", []):
        source = Path(scenario["source"])
        grouped[(scenario["suite"], scenario.get("kind", ""),
                 str(source.parent.parent))].append(scenario)
    protocol = plan.get("protocol") or {}
    repetitions = int(protocol.get("repetitions", 1))
    warmups = int(protocol.get("warmups", 0))
    output = {
        "schema_version": "cqf-bench-plan-results-v1",
        "plan_id": plan["plan_id"],
        "protocol": protocol,
        # What actually ran, so a comparison can check it against the plan.
        "executed": {"timeout_seconds": timeout, **{
            key: (core_context or {}).get(key) for key in _EXECUTED_FIELDS}},
        "engines": [],
    }
    for engine in engines:
        trials = []
        executors: dict[frozenset, SyntheaExecutor] = {}

        def core_executor(ids: set[str]) -> SyntheaExecutor:
            """One prepared executor per scenario set, shared by every trial."""
            key = frozenset(ids)
            if key not in executors:
                executors[key] = SyntheaExecutor(
                    engine, core_context["pool_dir"], core_context["pool_manifest"],
                    core_context["catalog_dir"], core_context["answer_key"],
                    scale=core_context["scale"], seed=core_context.get("seed", 0),
                    timeout=timeout, max_patients=core_context.get("max_patients"),
                    artifact_state=core_context.get("artifact_state", {}).get(engine.name),
                    scenario_ids=ids,
                )
                executors[key].prepare()
            return executors[key]

        def run_trial(trial_index: int) -> dict:
            elapsed = 0.0  # scenario execution only: no artifact install or fixture loading
            records: list[dict] = []
            for (suite, kind, suite_path), scenarios in grouped.items():
                ids = {s["id"] for s in scenarios}
                suite_dir = Path(suite_path)
                discovered = (capabilities or {}).get(engine.name)
                applicable = []
                for scenario in scenarios:
                    required = (scenario.get("definition") or {}).get("required_capabilities", [])
                    missing = missing_capabilities(required, discovered)
                    if missing:
                        records.append({
                            "id": scenario["id"], "status": UNSUPPORTED, "passed": False,
                            "reason": "missing capabilities: " + ", ".join(missing),
                            "missing_capabilities": missing,
                        })
                    else:
                        applicable.append(scenario)
                if not applicable:
                    continue
                ids = {s["id"] for s in applicable}
                if suite == "CONF":
                    runner = ConfRunner(engine, suite_dir, timeout=timeout, scenario_ids=ids)
                    started = time.perf_counter()
                    records.extend(runner.run_all())
                    elapsed += time.perf_counter() - started
                elif suite == "Q" and kind == "measure-compatibility":
                    records.extend(FixtureRunner(engine, suite_dir, timeout=timeout,
                                                 scenario_ids=ids).run_all())
                elif suite == "Q" and kind == "core-performance" and core_context:
                    executor = core_executor(ids)
                    mode = core_context.get("mode", "per-patient")
                    started = time.perf_counter()
                    records.extend(executor.run_all(mode=mode))
                    elapsed += time.perf_counter() - started
                else:
                    records.extend({
                        "id": s["id"], "status": NOT_RUN, "passed": False,
                        "reason": f"no plan runner registered for suite={suite} kind={s.get('kind')}",
                    } for s in scenarios)
            for record in records:
                record["trial"] = trial_index
            return {"trial": trial_index, "seconds": elapsed, "scenarios": records}

        for warmup_index in range(warmups):
            run_trial(-(warmup_index + 1))
        for trial_index in range(repetitions):
            trials.append(run_trial(trial_index))
        samples = [trial["seconds"] for trial in trials]
        output["engines"].append({
            "engine": engine.name,
            "adapter": engine.adapter,
            "trials": trials,
            "timing": summarize(samples),
            # Compatibility view for one-trial consumers.
            "scenarios": trials[0]["scenarios"] if len(trials) == 1 else [
                scenario for trial in trials for scenario in trial["scenarios"]
            ],
        })
    return output


def write_plan_results(path: Path, results: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=2) + "\n")
