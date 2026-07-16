#!/usr/bin/env python3
"""Import a curated Blaze evaluate-measure fixture corpus into CQF Bench.

The imported CQL and source Bundles are byte-for-byte copies of upstream Blaze
fixtures.  ``bundle.json`` adds the FHIR Library resource that Blaze's own test
harness synthesizes at runtime, making each fixture self-contained for engines
that accept a transaction Bundle followed by ``Measure/$evaluate-measure``.

Each fixture intentionally keeps the upstream resource ids.  Run fixtures in
fresh/isolated engine state; loading more than one at once will cause collisions.
"""
from __future__ import annotations

import argparse
import base64
import copy
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


UPSTREAM_REPOSITORY = "https://github.com/samply/blaze"
UPSTREAM_FIXTURE_PATH = (
    "modules/operation-measure-evaluate-measure/test/blaze/fhir/operation/"
    "evaluate_measure"
)


@dataclass(frozen=True)
class Fixture:
    scenario_id: str
    upstream_name: str
    title: str
    features: tuple[str, ...]
    first_population_count: int
    stratifier: dict[str, Any] | None = None


FIXTURES = (
    Fixture(
        "Q10",
        "q1",
        "Primitive gender and data-absent-reason extension",
        ("primitive-elements", "extensions", "null-semantics"),
        2,
    ),
    Fixture(
        "Q11",
        "q18-specimen-bmi",
        "Specimen context and BMI quantity",
        ("specimen-context", "quantity", "resource-retrieve"),
        1,
    ),
    Fixture(
        "Q12",
        "q28-relationship-procedure-condition",
        "Procedure to Condition relationship join",
        ("with-clause", "reference-join", "procedure", "condition"),
        1,
    ),
    Fixture(
        "Q13",
        "q33-incompatible-quantities",
        "Incompatible quantity handling",
        ("quantity", "ucum", "incompatible-units", "null-semantics"),
        1,
    ),
    Fixture(
        "Q14",
        "q38-di-surv",
        "Diagnosis and encounter temporal relationship",
        ("temporal", "condition", "encounter", "interval"),
        2,
    ),
    Fixture(
        "Q15",
        "q46-between-date",
        "Choice date extraction and between",
        ("choice-types", "date", "between", "temporal"),
        1,
    ),
    Fixture(
        "Q16",
        "q52-sort-with-missing-values",
        "Sort with missing onset values",
        ("sort", "missing-data", "choice-types", "stratifier"),
        1,
        {
            "strata_count": 1,
            "first_population_count": 1,
            "upstream_display_text": "Condition[id = 0, t = 1, last-change-t = 1]",
            "upstream_display_text_portable": False,
        },
    ),
    Fixture(
        "Q17",
        "q63-blood-pressure",
        "Observation components and typed quantities",
        ("observation-component", "ofType", "quantity", "ucum"),
        1,
    ),
    Fixture(
        "Q18",
        "q64-in-value-set-gender",
        "Primitive code membership in a ValueSet",
        ("valueset", "membership", "primitive-code"),
        1,
    ),
    Fixture(
        "Q19",
        "q69-encounter-during-study-period",
        "Encounter interval during measurement period",
        ("encounter", "interval", "during", "measurement-period"),
        2,
    ),
)


def _library_name(cql: str) -> str:
    match = re.search(r'^\s*library\s+(?:"([^"]+)"|([A-Za-z][\w-]*))', cql, re.MULTILINE)
    if not match:
        raise ValueError("CQL has no library declaration")
    return match.group(1) or match.group(2)


def _source_revision(source: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def _fixture_dir(source: Path) -> Path:
    direct = source / "q1.cql"
    if direct.is_file():
        return source
    nested = source / UPSTREAM_FIXTURE_PATH
    if nested.is_dir():
        return nested
    raise FileNotFoundError(
        f"{source} is neither a Blaze checkout nor an evaluate_measure fixture directory"
    )


def _measure_and_canonical(bundle: dict[str, Any]) -> tuple[dict[str, Any], str]:
    measures = [
        entry.get("resource")
        for entry in bundle.get("entry", [])
        if entry.get("resource", {}).get("resourceType") == "Measure"
    ]
    if len(measures) != 1:
        raise ValueError(f"expected exactly one Measure, found {len(measures)}")
    measure = measures[0]
    libraries = measure.get("library", [])
    if len(libraries) != 1 or not isinstance(libraries[0], str):
        raise ValueError("expected Measure.library to contain one canonical string")
    return measure, libraries[0]


def _executable_bundle(source_bundle: dict[str, Any], cql: str) -> dict[str, Any]:
    bundle = copy.deepcopy(source_bundle)
    if bundle.get("resourceType") != "Bundle" or bundle.get("type") != "transaction":
        raise ValueError("fixture data must be a FHIR transaction Bundle")
    _, canonical = _measure_and_canonical(bundle)
    library_id = canonical.rsplit("/", 1)[-1].split("|", 1)[0] or "0"
    library = {
        "resourceType": "Library",
        "id": library_id,
        "url": canonical.split("|", 1)[0],
        "name": _library_name(cql),
        "status": "active",
        "type": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/library-type",
                    "code": "logic-library",
                }
            ]
        },
        "content": [
            {
                "contentType": "text/cql",
                "data": base64.b64encode(cql.encode("utf-8")).decode("ascii"),
            }
        ],
    }
    bundle.setdefault("entry", []).append(
        {
            "resource": library,
            "request": {"method": "PUT", "url": f"Library/{library_id}"},
        }
    )
    return bundle


def _scenario(fixture: Fixture, revision: str) -> dict[str, Any]:
    expected: dict[str, Any] = {
        "report_resource_type": "MeasureReport",
        "first_population_count": fixture.first_population_count,
    }
    if fixture.stratifier:
        expected["first_stratifier"] = fixture.stratifier
    return {
        "id": fixture.scenario_id,
        "suite": "Q",
        "name": fixture.title,
        "kind": "measure-compatibility",
        "features": list(fixture.features),
        "setup": {
            "bundle": "bundle.json",
            "isolation": "fresh-engine-state",
            "reason": "Upstream fixtures reuse ids such as Patient/0 and Measure/0.",
        },
        "request": {
            "method": "POST",
            "path": "/Measure/0/$evaluate-measure",
            "query": {
                "periodStart": "2000-01-01",
                "periodEnd": "2100-01-01",
                "reportType": "population",
            },
        },
        "expected": expected,
        "provenance": {
            "repository": UPSTREAM_REPOSITORY,
            "revision": revision,
            "cql": f"{UPSTREAM_FIXTURE_PATH}/{fixture.upstream_name}.cql",
            "data": f"{UPSTREAM_FIXTURE_PATH}/{fixture.upstream_name}.json",
            "assertions": f"{UPSTREAM_FIXTURE_PATH}/measure_test.clj",
            "license": "Apache-2.0",
            "modifications": (
                "source files are unchanged; bundle.json adds the Library resource "
                "synthesized by the upstream test harness"
            ),
        },
    }


def import_fixtures(source: Path, output: Path) -> None:
    fixtures = _fixture_dir(source)
    revision = _source_revision(source if (source / ".git").exists() else fixtures)
    output.mkdir(parents=True, exist_ok=True)

    for fixture in FIXTURES:
        cql_path = fixtures / f"{fixture.upstream_name}.cql"
        bundle_path = fixtures / f"{fixture.upstream_name}.json"
        if not cql_path.is_file() or not bundle_path.is_file():
            raise FileNotFoundError(f"missing upstream fixture {fixture.upstream_name}")

        cql = cql_path.read_text()
        source_bundle_text = bundle_path.read_text()
        source_bundle = json.loads(source_bundle_text)
        executable = _executable_bundle(source_bundle, cql)

        scenario_dir = output / fixture.scenario_id
        scenario_dir.mkdir(parents=True, exist_ok=True)
        (scenario_dir / "library.cql").write_text(cql)
        (scenario_dir / "source-bundle.json").write_text(source_bundle_text)
        (scenario_dir / "bundle.json").write_text(json.dumps(executable, indent=2) + "\n")
        (scenario_dir / "scenario.yaml").write_text(
            yaml.safe_dump(_scenario(fixture, revision), sort_keys=False, width=100)
        )

    suite = {
        "suite_id": "Q",
        "description": (
            "Fixture-backed queries Q10-Q19, contributed to the Q namespace. Derived, "
            "with thanks, from the Blaze project's evaluate-measure integration tests. "
            "Correctness-only: latency "
            "results are not comparable unless setup isolation is outside timing."
        ),
        "source": {"repository": UPSTREAM_REPOSITORY, "revision": revision},
        "execution": {
            "operation": "Measure/$evaluate-measure",
            "isolation": "fresh-engine-state-per-scenario",
        },
        "scenario_ids": [fixture.scenario_id for fixture in FIXTURES],
    }
    (output / "suite.yaml").write_text(yaml.safe_dump(suite, sort_keys=False, width=100))
    print(f"Imported {len(FIXTURES)} Blaze fixtures at {revision} into {output}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Blaze checkout or its evaluate_measure fixture directory",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("bench/scenarios/blaze-derived"),
        help="output directory (default: bench/scenarios/blaze-derived)",
    )
    args = parser.parse_args()
    import_fixtures(args.source.resolve(), args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
