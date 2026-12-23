"""Validate a user-supplied FHIR clinical-measure pilot package."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml


class MeasurePilotError(ValueError):
    pass


REQUIRED_MANIFEST_FIELDS = (
    "measure_id", "measure_version", "model", "source_revision", "license",
    "measurement_period", "expected_results",
)


def validate_package(package_dir: Path) -> dict[str, Any]:
    package_dir = Path(package_dir)
    manifest_path = package_dir / "manifest.yaml"
    if not manifest_path.exists():
        raise MeasurePilotError(f"missing manifest.yaml: {package_dir}")
    manifest = yaml.safe_load(manifest_path.read_text()) or {}
    errors = [f"manifest missing {field}" for field in REQUIRED_MANIFEST_FIELDS
              if field not in manifest]
    resources: dict[tuple[str, str], dict] = {}
    for path in sorted(package_dir.rglob("*.json")):
        if path.name in {"manifest.json", "expected-results.json"}:
            continue
        try:
            resource = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"invalid JSON: {path}: {exc}")
            continue
        if resource.get("resourceType") and resource.get("id"):
            resources[(resource["resourceType"], resource["id"])] = resource
    measure_id = ("Measure", str(manifest.get("measure_id", "")))
    if measure_id not in resources:
        errors.append(f"missing Measure resource: {measure_id[1]}")
    dependencies = []
    for (rtype, rid), resource in resources.items():
        if rtype == "Measure":
            for canonical in resource.get("library", []) or []:
                dependencies.append(("Library", canonical))
        if rtype == "Library":
            for related in resource.get("relatedArtifact", []) or []:
                if related.get("type") in {"depends-on", "composed-of"}:
                    dependencies.append(("dependency", related.get("resource")))
    unresolved = []
    for kind, reference in dependencies:
        if not reference:
            unresolved.append(f"empty {kind} dependency")
            continue
        if kind == "Library":
            if not any(reference.endswith(f"/{rid}") or reference == resource.get("url")
                       for (rtype, rid), resource in resources.items() if rtype == "Library"):
                unresolved.append(f"unresolved Library dependency: {reference}")
    errors.extend(unresolved)
    return {
        "valid": not errors,
        "errors": errors,
        "manifest": manifest,
        "resource_count": len(resources),
        "dependencies": dependencies,
        "unresolved_dependencies": unresolved,
        "rights_review_required": not bool(manifest.get("rights_reviewed", False)),
    }
