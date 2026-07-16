"""Structural and provenance checks for the Blaze-derived fixture corpus (Q10-Q19)."""
from __future__ import annotations

import base64
import json
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SUITE_DIR = ROOT / "bench" / "scenarios" / "blaze-derived"


def _load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text()) or {}


class TestBlazeDerivedScenarios(unittest.TestCase):
    def test_suite_is_complete_and_self_contained(self) -> None:
        suite = _load_yaml(SUITE_DIR / "suite.yaml")
        ids = suite["scenario_ids"]

        self.assertEqual(suite["suite_id"], "Q")
        self.assertEqual(len(ids), 10)
        self.assertEqual(len(set(ids)), len(ids))
        self.assertEqual(
            suite["execution"]["isolation"], "fresh-engine-state-per-scenario"
        )

        for scenario_id in ids:
            with self.subTest(scenario=scenario_id):
                scenario_dir = SUITE_DIR / scenario_id
                self.assertTrue(scenario_dir.is_dir())
                self.assertTrue(
                    {
                        "library.cql",
                        "source-bundle.json",
                        "bundle.json",
                        "scenario.yaml",
                    }.issubset(path.name for path in scenario_dir.iterdir())
                )

    def test_executable_bundles_add_only_the_runtime_library(self) -> None:
        suite = _load_yaml(SUITE_DIR / "suite.yaml")

        for scenario_id in suite["scenario_ids"]:
            with self.subTest(scenario=scenario_id):
                scenario_dir = SUITE_DIR / scenario_id
                cql = (scenario_dir / "library.cql").read_text()
                source_bundle = json.loads((scenario_dir / "source-bundle.json").read_text())
                bundle = json.loads((scenario_dir / "bundle.json").read_text())

                self.assertEqual(bundle["resourceType"], "Bundle")
                self.assertEqual(bundle["type"], "transaction")
                self.assertEqual(bundle["entry"][:-1], source_bundle["entry"])
                self.assertEqual(len(bundle["entry"]), len(source_bundle["entry"]) + 1)

                library_entry = bundle["entry"][-1]
                library = library_entry["resource"]
                self.assertEqual(library["resourceType"], "Library")
                self.assertEqual(
                    library_entry["request"],
                    {"method": "PUT", "url": f"Library/{library['id']}"},
                )
                decoded = base64.b64decode(library["content"][0]["data"]).decode("utf-8")
                self.assertEqual(decoded, cql)

    def test_scenarios_pin_provenance_and_expected_counts(self) -> None:
        suite = _load_yaml(SUITE_DIR / "suite.yaml")
        revision = suite["source"]["revision"]

        self.assertEqual(len(revision), 40)
        for scenario_id in suite["scenario_ids"]:
            with self.subTest(scenario=scenario_id):
                scenario = _load_yaml(SUITE_DIR / scenario_id / "scenario.yaml")
                self.assertEqual(scenario["id"], scenario_id)
                self.assertEqual(scenario["suite"], "Q")
                self.assertEqual(scenario["kind"], "measure-compatibility")
                self.assertEqual(scenario["setup"]["isolation"], "fresh-engine-state")
                self.assertEqual(
                    scenario["request"]["path"], "/Measure/0/$evaluate-measure"
                )
                self.assertEqual(
                    scenario["expected"]["report_resource_type"], "MeasureReport"
                )
                self.assertIsInstance(
                    scenario["expected"]["first_population_count"], int
                )
                self.assertEqual(scenario["provenance"]["revision"], revision)
                self.assertEqual(scenario["provenance"]["license"], "Apache-2.0")
