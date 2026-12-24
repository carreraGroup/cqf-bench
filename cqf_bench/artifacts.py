"""Content-addressed clinical-artifact manifests.

Artifacts are kept separate from patient datasets: changing CQL, ELM, Measures,
ValueSets, parameters, or dependencies must not invalidate patient preparation.
This module currently fingerprints the generated FHIR artifact files; adapter
installation/reuse policy remains engine-specific.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

ARTIFACT_SCHEMA = "cqf-bench-artifacts-v1"


class ArtifactError(RuntimeError):
    """Raised when an artifact set is missing or has changed unexpectedly."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


# Resource.meta fields a FHIR server assigns on write; they say nothing about content.
_SERVER_META = ("versionId", "lastUpdated", "source")


def resource_sha256(resource: dict[str, Any]) -> str:
    """Hash a FHIR resource's content, ignoring server-assigned ``meta`` fields.

    A resource read back from a server hashes the same as the resource that was written.
    Client-supplied metadata (``profile``, ``tag``, ``security``) still counts as content.
    """
    doc = dict(resource)
    if isinstance(doc.get("meta"), dict):
        meta = {k: v for k, v in doc["meta"].items() if k not in _SERVER_META}
        if meta:
            doc["meta"] = meta
        else:
            del doc["meta"]
    return hashlib.sha256(_canonical(doc)).hexdigest()


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(catalog_dir: Path) -> dict[str, Any]:
    """Fingerprint all executable artifact JSON files below a catalog directory."""
    catalog_dir = Path(catalog_dir)
    files = []
    for path in sorted(catalog_dir.glob("*/**/*.json")):
        if path.name == "artifact-manifest.json":
            continue
        rel = path.relative_to(catalog_dir).as_posix()
        doc = json.loads(path.read_text())
        files.append({
            "path": rel,
            "sha256": _sha256(path),
            "bytes": path.stat().st_size,
            "resource_type": doc.get("resourceType"),
            "resource_id": doc.get("id"),
            "canonical_sha256": resource_sha256(doc),
        })
    if not files:
        raise ArtifactError(f"no artifact JSON files found in {catalog_dir}")
    artifact_set_id = hashlib.sha256(_canonical(files)).hexdigest()
    return {"schema": ARTIFACT_SCHEMA, "artifact_set_id": artifact_set_id, "files": files}


def write_manifest(catalog_dir: Path) -> dict[str, Any]:
    catalog_dir = Path(catalog_dir)
    manifest = build_manifest(catalog_dir)
    target = catalog_dir / "artifact-manifest.json"
    tmp = catalog_dir / f".artifact-manifest-{uuid.uuid4().hex}.tmp"
    tmp.write_text(json.dumps(manifest, indent=2) + "\n")
    tmp.replace(target)
    return manifest


def validate(catalog_dir: Path, manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    """Re-hash every artifact and reject missing, extra, or modified files."""
    catalog_dir = Path(catalog_dir)
    if manifest is None:
        path = catalog_dir / "artifact-manifest.json"
        try:
            manifest = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError) as exc:
            raise ArtifactError(f"invalid artifact manifest: {path}") from exc
    if manifest.get("schema") != ARTIFACT_SCHEMA:
        raise ArtifactError(f"unsupported artifact schema in {catalog_dir}")
    expected = {entry["path"]: entry for entry in manifest.get("files", [])}
    actual_paths = {
        path.relative_to(catalog_dir).as_posix()
        for path in catalog_dir.glob("*/**/*.json")
        if path.name != "artifact-manifest.json"
    }
    if actual_paths != set(expected):
        raise ArtifactError(f"artifact file set mismatch in {catalog_dir}")
    for rel, entry in expected.items():
        path = catalog_dir / rel
        actual = _sha256(path)
        if actual != entry["sha256"]:
            raise ArtifactError(f"artifact hash mismatch: {rel}")
    rebuilt = build_manifest(catalog_dir)
    if rebuilt["artifact_set_id"] != manifest.get("artifact_set_id"):
        raise ArtifactError(f"artifact-set identity mismatch in {catalog_dir}")
    return manifest


def read_install_state(path: Path) -> dict[str, Any] | None:
    """Read optional install evidence; absence is a normal cache miss."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        doc = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise ArtifactError(f"invalid artifact install state: {path}") from exc
    if not isinstance(doc, dict) or doc.get("schema") != "cqf-bench-artifact-install-v1":
        raise ArtifactError(f"unsupported artifact install state: {path}")
    return doc


def write_install_state(path: Path, *, engine: str, engine_version: str,
                        artifact_manifest: dict[str, Any], records: list[dict[str, Any]]) -> dict[str, Any]:
    """Persist install evidence only after the adapter has completed its pass."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    state = {
        "schema": "cqf-bench-artifact-install-v1",
        "engine": engine,
        "engine_version": engine_version,
        "artifact_set_id": artifact_manifest["artifact_set_id"],
        "artifacts": records,
    }
    tmp = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    tmp.replace(path)
    return state
