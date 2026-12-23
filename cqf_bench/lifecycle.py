"""Local dataset lifecycle primitives for CQF Bench 2.0.

This module is deliberately small. It wraps the existing pool and expander rather
than replacing them, giving materialized datasets a stable logical identity,
atomic cache publication, and a reusable patient-ID sidecar. Engine preparation
will build on the same identity in a later M1 slice.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import expander
from .synthea import sha256_file

DATASET_SCHEMA = "cqf-bench-dataset-v1"
TARGET_SCHEMA = "cqf-bench-prepared-target-v1"


class DatasetCacheError(RuntimeError):
    """Raised when a cache entry exists but cannot be trusted or reused."""


@dataclass(frozen=True)
class DatasetArtifact:
    path: Path
    manifest: dict[str, Any]
    cache_hit: bool


@dataclass(frozen=True)
class PreparedTarget:
    path: Path
    manifest: dict[str, Any]


def _canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def target_identity(*, dataset_id: str, engine: str, engine_version: str,
                    config: dict[str, Any], storage_identity: str,
                    preparation_protocol: str = "default") -> tuple[str, dict[str, Any]]:
    """Hash the state that must match before a prepared target can be reused.

    ``config`` must contain only semantic, non-secret settings. Credentials and
    transient endpoints belong in the run environment, not in the identity.
    """
    inputs = {
        "schema": TARGET_SCHEMA,
        "dataset_id": dataset_id,
        "engine": engine,
        "engine_version": engine_version,
        "config": config,
        "storage_identity": storage_identity,
        "preparation_protocol": preparation_protocol,
    }
    return hashlib.sha256(_canonical_json(inputs)).hexdigest(), inputs


def dataset_identity(pool_manifest: dict, *, scale: int, seed: int = 0,
                    profile: str = "default") -> tuple[str, dict[str, Any]]:
    """Return a logical dataset hash and the exact inputs hashed into it.

    Storage format is intentionally absent: changing compression must not change
    the logical dataset identity. The source pool hash and expander version are
    included so a changed corpus or transformation cannot silently reuse data.
    """
    inputs = {
        "schema": DATASET_SCHEMA,
        "pool_sha256": pool_manifest.get("pool_sha256"),
        "pool_scale": pool_manifest.get("scale"),
        "expander": expander.EXPANDER_VERSION,
        "scale": int(scale),
        "seed": int(seed),
        "profile": profile,
    }
    return hashlib.sha256(_canonical_json(inputs)).hexdigest(), inputs


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise DatasetCacheError(f"invalid dataset cache manifest: {path}") from exc
    if not isinstance(value, dict):
        raise DatasetCacheError(f"dataset cache manifest is not an object: {path}")
    return value


def validate_dataset(path: Path, *, expected_id: str | None = None) -> dict:
    """Validate the manifest, data hash, sidecar hash and completion marker."""
    path = Path(path)
    manifest = _read_json(path / "manifest.json")
    if manifest.get("schema") != DATASET_SCHEMA:
        raise DatasetCacheError(f"unsupported dataset manifest schema in {path}")
    if expected_id is not None and manifest.get("dataset_id") != expected_id:
        raise DatasetCacheError(f"dataset identity mismatch in {path}")
    if not (path / ".complete").is_file():
        raise DatasetCacheError(f"dataset cache entry is incomplete: {path}")
    data_path = path / manifest.get("data", {}).get("file", "")
    if not data_path.is_file():
        raise DatasetCacheError(f"dataset data file is missing: {data_path}")
    actual = sha256_file(data_path)
    if actual != manifest.get("data_sha256"):
        raise DatasetCacheError(f"dataset data hash mismatch in {path}")
    sidecar = path / manifest.get("patient_sidecar", "patients.json")
    if not sidecar.is_file():
        raise DatasetCacheError(f"dataset patient sidecar is missing: {sidecar}")
    if sha256_file(sidecar) != manifest.get("patient_sidecar_sha256"):
        raise DatasetCacheError(f"dataset patient sidecar hash mismatch in {path}")
    return manifest


def record_prepared_target(
    target_dir: Path,
    *,
    dataset: dict[str, Any],
    engine: str,
    engine_version: str,
    config: dict[str, Any],
    storage_identity: str,
    preparation_protocol: str = "default",
    verification: dict[str, Any] | None = None,
    evidence: dict[str, Any] | None = None,
) -> PreparedTarget:
    """Record preparation evidence after an adapter has actually prepared a target.

    This function never infers readiness from a local memo. Callers must supply
    explicit verification evidence. A target with ``verified: false`` is useful
    diagnostic state but cannot be accepted by :func:`validate_prepared_target`.
    """
    if not dataset.get("dataset_id"):
        raise ValueError("dataset manifest must contain dataset_id")
    target_id, inputs = target_identity(
        dataset_id=dataset["dataset_id"], engine=engine, engine_version=engine_version,
        config=config, storage_identity=storage_identity,
        preparation_protocol=preparation_protocol,
    )
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    verification_doc = verification or {"verified": False, "level": "none"}
    manifest = {
        "schema": TARGET_SCHEMA,
        "target_id": target_id,
        "identity_inputs": inputs,
        "dataset_id": dataset["dataset_id"],
        "engine": engine,
        "engine_version": engine_version,
        "status": "READY" if verification_doc.get("verified", False) else "UNVERIFIED",
        "verification": verification_doc,
        "evidence": evidence or {},
    }
    tmp = target_dir / f".target-manifest-{uuid.uuid4().hex}.tmp"
    _write_json(tmp, manifest)
    tmp.replace(target_dir / "target-manifest.json")
    (target_dir / ".complete").write_text(target_id + "\n")
    return PreparedTarget(target_dir, manifest)


def validate_prepared_target(
    target_dir: Path,
    *,
    dataset_id: str,
    engine: str,
    engine_version: str,
    config: dict[str, Any],
    storage_identity: str,
    preparation_protocol: str = "default",
) -> dict[str, Any]:
    """Validate a target identity and require explicit verified evidence."""
    target_dir = Path(target_dir)
    manifest = _read_json(target_dir / "target-manifest.json")
    if manifest.get("schema") != TARGET_SCHEMA:
        raise DatasetCacheError(f"unsupported prepared-target schema in {target_dir}")
    expected_id, _ = target_identity(
        dataset_id=dataset_id, engine=engine, engine_version=engine_version,
        config=config, storage_identity=storage_identity,
        preparation_protocol=preparation_protocol,
    )
    if manifest.get("target_id") != expected_id:
        raise DatasetCacheError(f"prepared-target identity mismatch in {target_dir}")
    if not (manifest.get("verification") or {}).get("verified", False):
        raise DatasetCacheError(f"prepared target is unverified: {target_dir}")
    if manifest.get("status") != "READY":
        raise DatasetCacheError(f"prepared target is not ready: {target_dir}")
    if not (target_dir / ".complete").is_file():
        raise DatasetCacheError(f"prepared-target entry is incomplete: {target_dir}")
    return manifest


def _write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n")


def materialize_cached(
    pool_dir: Path,
    pool_manifest: dict,
    *,
    scale: int,
    seed: int = 0,
    cache_dir: Path,
    profile: str = "default",
    fmt: str = "ndjson-zst",
) -> DatasetArtifact:
    """Materialize a verified dataset once and reuse it on later calls.

    A corrupt or incomplete entry is refused rather than deleted. New content is
    written below a unique temporary directory and published with one directory
    rename only after data, manifest and patient sidecar have been written.
    """
    if scale < 1:
        raise ValueError("scale must be >= 1")
    dataset_id, inputs = dataset_identity(pool_manifest, scale=scale, seed=seed, profile=profile)
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    dest = cache_dir / dataset_id
    if dest.exists():
        return DatasetArtifact(dest, validate_dataset(dest, expected_id=dataset_id), True)

    temp = cache_dir / f".{dataset_id}.tmp-{uuid.uuid4().hex}"
    try:
        temp.mkdir()
        k_tiles, max_patients = expander.resolve_tiles(pool_manifest["scale"], scale=scale)
        generated = expander.write_expanded_corpus(
            pool_dir, pool_manifest, temp, k_tiles, seed=seed, fmt=fmt,
            max_patients=max_patients,
        )
        patients = [
            {"patient_id": patient_id, "base_patient_id": base_id}
            for patient_id, base_id in expander.iter_expanded_patient_ids(
                pool_dir, pool_manifest, k_tiles, seed, max_patients
            )
        ]
        sidecar_name = "patients.json"
        sidecar_path = temp / sidecar_name
        _write_json(sidecar_path, {
            "schema": "cqf-bench-patient-index-v1",
            "dataset_id": dataset_id,
            "patients": patients,
        })
        data_path = temp / generated["data"]["file"]
        manifest = {
            **generated,
            "schema": DATASET_SCHEMA,
            "dataset_id": dataset_id,
            "identity_inputs": inputs,
            "requested_scale": scale,
            "data_sha256": sha256_file(data_path),
            "patient_sidecar": sidecar_name,
            "patient_sidecar_sha256": sha256_file(sidecar_path),
        }
        _write_json(temp / "manifest.json", manifest)
        (temp / ".complete").write_text(dataset_id + "\n")
        try:
            # Publish the directory without replacing an existing cache entry.
            # The completion marker is moved last, so a crash leaves an entry
            # that is visible for diagnosis but can never validate as complete.
            dest.mkdir()
        except FileExistsError:
            # Another process won the race. Reuse it only if it is valid.
            return DatasetArtifact(dest, validate_dataset(dest, expected_id=dataset_id), True)
        children = sorted(temp.iterdir(), key=lambda child: child.name == ".complete")
        for child in children:
            child.rename(dest / child.name)
        temp.rmdir()
        return DatasetArtifact(dest, validate_dataset(dest, expected_id=dataset_id), False)
    except Exception:
        # The temporary directory is intentionally left for diagnosis; it is not
        # reachable through the cache key and can never validate as a cache hit.
        raise
