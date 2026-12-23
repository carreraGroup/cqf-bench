"""Unified scenario catalog and executable run-plan primitives.

The existing Q, CONF, and fixture files remain the source of truth. This module
adds one validated view over them without forcing unlike execution surfaces into
one fake REST contract.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml

from .protocol import validate as validate_protocol

PLAN_SCHEMA = "cqf-bench-run-plan-v1"


class ScenarioCatalogError(ValueError):
    """Raised for invalid or ambiguous scenario catalogs."""


@dataclass(frozen=True)
class Scenario:
    id: str
    suite: str
    kind: str
    path: str
    definition: dict[str, Any]


def _load_yaml(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text()) or {}
    if not isinstance(value, dict):
        raise ScenarioCatalogError(f"scenario must be a mapping: {path}")
    return value


def load_suite(suite_dir: Path) -> list[Scenario]:
    """Load one suite and all child ``scenario.yaml`` files."""
    suite_dir = Path(suite_dir)
    suite_meta_path = suite_dir / "suite.yaml"
    suite_meta = _load_yaml(suite_meta_path) if suite_meta_path.exists() else {}
    suite = str(suite_meta.get("suite_id") or suite_dir.name)
    paths = sorted(suite_dir.glob("*/scenario.yaml"))
    scenarios: list[Scenario] = []
    for path in paths:
        definition = _load_yaml(path)
        sid = definition.get("id")
        if not isinstance(sid, str) or not sid:
            raise ScenarioCatalogError(f"scenario has no non-empty id: {path}")
        kind = str(definition.get("kind") or suite.lower())
        scenarios.append(Scenario(
            id=sid, suite=suite, kind=kind,
            path=path.as_posix(), definition=definition,
        ))
    return scenarios


def load_catalog(suite_dirs: Iterable[Path]) -> list[Scenario]:
    """Load suites and reject duplicate scenario IDs across suite boundaries."""
    scenarios = []
    seen: dict[str, str] = {}
    for suite_dir in suite_dirs:
        for scenario in load_suite(suite_dir):
            previous = seen.get(scenario.id)
            if previous:
                raise ScenarioCatalogError(
                    f"duplicate scenario id {scenario.id}: {previous} and {scenario.path}"
                )
            seen[scenario.id] = scenario.path
            scenarios.append(scenario)
    return scenarios


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def build_plan(
    scenarios: Iterable[Scenario],
    *,
    engines: list[str],
    workload: str,
    dataset_id: str | None = None,
    artifact_set_id: str | None = None,
    timeout_seconds: float = 120.0,
    repetitions: int = 1,
    warmups: int = 0,
    cache_state: str = "declared-by-plan",
    isolation: str = "declared-by-scenario",
) -> dict[str, Any]:
    """Create a deterministic plan; execution remains adapter-specific."""
    if not engines:
        raise ScenarioCatalogError("a run plan requires at least one engine")
    try:
        protocol = validate_protocol(timeout_seconds=timeout_seconds, repetitions=repetitions,
                                     warmups=warmups, cache_state=cache_state)
    except ValueError as exc:
        raise ScenarioCatalogError(str(exc)) from exc
    entries = [{
        "id": s.id,
        "suite": s.suite,
        "kind": s.kind,
        "source": s.path,
        "definition": s.definition,
    } for s in scenarios]
    body = {
        "schema": PLAN_SCHEMA,
        "engines": list(engines),
        "workload": workload,
        "dataset_id": dataset_id,
        "artifact_set_id": artifact_set_id,
        "protocol": {**protocol, "isolation": isolation},
        "scenarios": entries,
    }
    plan_id = hashlib.sha256(_canonical(body)).hexdigest()
    return {"plan_id": plan_id, **body}


def write_plan(path: Path, plan: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2) + "\n")
