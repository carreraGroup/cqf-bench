#!/usr/bin/env python
"""Structurally validate the folder-based CONF conformance suite.

CONF### probes are the only folder-based scenarios. Each lives in
`bench/scenarios/tpcqf/<CONF_ID>/scenario.yaml` and is a single request
classified by HTTP status. (Capability CAP### scenarios are defined in code in
`cqf_bench/catalog.py` and materialized by `generate.py` — they are not folders.)

This checks every id listed in `suite.yaml` has a well-formed `scenario.yaml`,
and that no CONF folder is silently omitted from the suite.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml

REQUIRED_KEYS = {"id", "name", "method", "path", "expected_http"}
HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


def validate_http_policy(policy: Any, context: str, errors: list[str]) -> None:
    if not isinstance(policy, dict):
        errors.append(f"{context}: expected_http must be an object")
        return
    if not isinstance(policy.get("success"), list) or not policy.get("success"):
        errors.append(f"{context}: expected_http.success must be a non-empty list")
    for bucket in ("unsupported", "warning", "fail"):
        val = policy.get(bucket)
        if val is not None and not isinstance(val, list):
            errors.append(f"{context}: expected_http.{bucket} must be a list")


def validate_scenario_dir(base_dir: Path, scenario_id: str, errors: list[str]) -> None:
    scenario_file = base_dir / scenario_id / "scenario.yaml"
    if not scenario_file.exists():
        errors.append(f"{scenario_id}: missing scenario.yaml")
        return
    scenario = yaml.safe_load(scenario_file.read_text()) or {}

    for key in REQUIRED_KEYS:
        if key not in scenario:
            errors.append(f"{scenario_id}: missing required key '{key}' in scenario.yaml")
    if scenario.get("id") != scenario_id:
        errors.append(f"{scenario_id}: scenario.yaml id mismatch ({scenario.get('id')})")
    if str(scenario.get("method", "")).upper() not in HTTP_METHODS:
        errors.append(f"{scenario_id}: method must be one of {sorted(HTTP_METHODS)}")
    if not str(scenario.get("path", "")).startswith("/"):
        errors.append(f"{scenario_id}: path must start with '/'")
    for opt in ("query", "payload"):
        if opt in scenario and not isinstance(scenario[opt], dict):
            errors.append(f"{scenario_id}: {opt} must be an object")
    validate_http_policy(scenario.get("expected_http"), scenario_id, errors)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate folder-based CONF conformance suite")
    parser.add_argument("--suite", type=Path, default=Path("bench/scenarios/tpcqf/suite.yaml"))
    args = parser.parse_args()

    suite_file = args.suite
    if suite_file.is_dir():
        suite_file = suite_file / "suite.yaml"
    if not suite_file.exists():
        print(f"Suite file not found: {suite_file}")
        return 2

    suite = yaml.safe_load(suite_file.read_text()) or {}
    scenario_ids = suite.get("scenario_ids")
    if not isinstance(scenario_ids, list) or not scenario_ids:
        print(f"Invalid suite file {suite_file}: scenario_ids must be a non-empty list")
        return 2

    base_dir = suite_file.parent
    errors: list[str] = []
    for sid in scenario_ids:
        validate_scenario_dir(base_dir, str(sid), errors)

    # Ensure no scenario folder is silently omitted from the suite.
    listed = {str(x) for x in scenario_ids}
    for child in base_dir.iterdir():
        if child.is_dir() and (child / "scenario.yaml").exists() and child.name not in listed:
            errors.append(f"{child.name}: folder exists but is not listed in suite scenario_ids")

    if errors:
        print("Scenario validation failed:")
        for e in errors:
            print(f"- {e}")
        return 1

    print(f"Scenario validation OK: {len(scenario_ids)} CONF scenarios in {suite_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
