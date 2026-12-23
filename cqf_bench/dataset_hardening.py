"""Formal dataset provenance and integrity checks."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .synthea import iter_pool_patients, sha256_file

IMMUTABLE_REVISION = re.compile(r"^[0-9a-f]{40}$")
MUTABLE_MARKERS = ("master", "main", "latest", "branch")


def validate_pool(pool_dir: Path, *, formal: bool = False) -> dict[str, Any]:
    pool_dir = Path(pool_dir)
    manifest = json.loads((pool_dir / "manifest.json").read_text())
    errors: list[str] = []
    warnings: list[str] = []
    data = pool_dir / manifest.get("data", {}).get("file", "")
    if manifest.get("layout") != "synthea-pool-v2":
        errors.append("unsupported pool layout")
    if not data.is_file():
        errors.append(f"missing data file: {data}")
    elif manifest.get("pool_sha256") != sha256_file(data):
        errors.append("pool_sha256 does not match data file")
    source = manifest.get("source") or {}
    revision = source.get("generator_revision") or source.get("synthea_version", "")
    if not IMMUTABLE_REVISION.fullmatch(str(revision)):
        message = "generator provenance is not an immutable upstream revision"
        (errors if formal else warnings).append(message)

    patients = resources = 0
    ids: set[str] = set()
    dangling = []
    if data.is_file():
        for patient_lines in iter_pool_patients(pool_dir, manifest):
            patients += 1
            owned: set[str] = set()
            resources += len(patient_lines)
            decoded = [json.loads(line) for line in patient_lines]
            for resource in decoded:
                key = f"{resource.get('resourceType')}/{resource.get('id')}"
                if key in ids:
                    errors.append(f"duplicate resource id: {key}")
                ids.add(key)
                owned.add(key)
            def walk(node):
                if isinstance(node, dict):
                    if isinstance(node.get("reference"), str):
                        ref = node["reference"]
                        if "/" in ref and not ref.startswith(("urn:", "#", "http://", "https://")) \
                                and "?" not in ref and ref not in owned:
                            dangling.append(ref)
                    for value in node.values():
                        walk(value)
                elif isinstance(node, list):
                    for value in node:
                        walk(value)
            for resource in decoded:
                walk(resource)
    if dangling:
        errors.append(f"dangling intra-patient references: {len(dangling)}")
    if patients != manifest.get("scale"):
        errors.append(f"patient count mismatch: {patients} != {manifest.get('scale')}")
    if resources != manifest.get("total_resources"):
        errors.append(f"resource count mismatch: {resources} != {manifest.get('total_resources')}")
    return {
        "valid": not errors,
        "formal": formal,
        "errors": errors,
        "warnings": warnings,
        "patients": patients,
        "resources": resources,
        "pool_sha256": manifest.get("pool_sha256"),
        "generator_revision": revision,
    }
