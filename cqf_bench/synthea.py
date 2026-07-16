"""Synthea → compact reference pool.

Reads Synthea FHIR R4 transaction bundles (one Bundle per patient), normalizes the
intra-bundle ``urn:uuid:`` references to literal ``ResourceType/id`` references, and
writes a compact, **patient-grouped** NDJSON(+zstd) pool plus a distribution manifest.

The pool is the seed the tiling expander (:mod:`cqf_bench.expander`) scales up at load
time. Storing it patient-grouped (each patient's resources contiguous, the ``Patient``
resource first) lets the expander recover patient boundaries with a cheap streaming
scan — a new ``Patient`` line starts a new patient.

Design notes:
- Synthea emits transaction bundles whose entries carry ``fullUrl: urn:uuid:<uuid>`` and
  whose intra-bundle references are ``urn:uuid:<uuid>``. We resolve those to
  ``ResourceType/id`` so the resources load via the existing PUT-by-id upsert path
  (:class:`cqf_bench.loading.BundleRestAdapter`) and produce resolvable literal refs.
- External *conditional* references (``Practitioner?identifier=…``, ``Location?…``) and
  contained (``#…``) references are left untouched — they are not query-relevant and are
  not part of the intra-patient graph the expander re-ids.
"""
from __future__ import annotations

import glob
import gzip
import hashlib
import json
import os
from pathlib import Path
from typing import Iterator

from .loading import _open_shard  # reuse the codec-by-suffix reader

try:  # optional, better ratio + speed than gzip
    import zstandard as _zstd  # type: ignore
except Exception:  # noqa: BLE001
    _zstd = None

POOL_LAYOUT = "synthea-pool-v1"


# ---- compressed NDJSON writers (shared by the pool builder + tiling expander) ----
def _ext(fmt: str) -> str:
    return {"ndjson": "ndjson", "ndjson-gz": "ndjson.gz", "ndjson-zst": "ndjson.zst"}[fmt]


def _open_writer(path: Path, fmt: str):
    if fmt == "ndjson":
        return open(path, "wb")
    if fmt == "ndjson-gz":
        return gzip.open(path, "wb", compresslevel=6)
    if fmt == "ndjson-zst":
        if _zstd is None:
            raise RuntimeError("ndjson-zst requested but the 'zstandard' package is not installed")
        return _zstd.ZstdCompressor(level=10).stream_writer(open(path, "wb"))
    raise ValueError(f"unknown format {fmt!r}")


# ---- hashing ---------------------------------------------------------------
def sha256_file(path: Path, _bufsize: int = 1 << 20) -> str:
    """Stream a file through sha256 (Python port of scripts/aws sha256_file)."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_bufsize), b""):
            h.update(chunk)
    return h.hexdigest()


# ---- reference normalization ----------------------------------------------
def _resolve_map(entries: list[dict]) -> dict[str, str]:
    """Map each entry's ``fullUrl`` (urn:uuid:X) → ``ResourceType/id``."""
    m: dict[str, str] = {}
    for e in entries:
        res = e.get("resource") or {}
        full = e.get("fullUrl")
        rtype = res.get("resourceType")
        rid = res.get("id")
        if full and rtype and rid:
            m[full] = f"{rtype}/{rid}"
    return m


def _rewrite_refs(node: object, resolve: dict[str, str]) -> None:
    """Recursively normalize references in place.

    - ``urn:uuid:X`` → ``ResourceType/id`` (resolvable literal reference).
    - Conditional references (``Type?identifier=…``) to infrastructure resources not in the
      pool (Practitioner / Organization / Location / Payer) are **dropped**: they are not
      query-relevant, and a strict engine (HAPI) rejects the unresolvable match URL in a
      transaction (HAPI-1091). Dropping keeps the pool self-contained and loadable anywhere.
    """
    if isinstance(node, dict):
        for key, val in list(node.items()):
            if key == "reference" and isinstance(val, str):
                if val in resolve:
                    node[key] = resolve[val]
                elif "?" in val:  # conditional reference to un-loaded infrastructure
                    del node[key]
            else:
                _rewrite_refs(val, resolve)
    elif isinstance(node, list):
        for item in node:
            _rewrite_refs(item, resolve)


def read_patient_bundles(fhir_dir: Path) -> Iterator[list[dict]]:
    """Yield each patient's normalized resource list (Patient resource first)."""
    for path in sorted(glob.glob(os.path.join(str(fhir_dir), "*.json"))):
        try:
            with open(path) as fh:
                bundle = json.load(fh)
        except (json.JSONDecodeError, OSError):
            continue
        if not isinstance(bundle, dict) or bundle.get("resourceType") != "Bundle":
            continue
        entries = bundle.get("entry", []) or []
        resolve = _resolve_map(entries)
        patient: dict | None = None
        rest: list[dict] = []
        for entry in entries:
            res = entry.get("resource")
            if not isinstance(res, dict) or "resourceType" not in res:
                continue
            _rewrite_refs(res, resolve)
            if res["resourceType"] == "Patient" and patient is None:
                patient = res
            else:
                rest.append(res)
        if patient is None:
            continue
        yield [patient, *rest]


# ---- compaction ------------------------------------------------------------
def _compact_line(res: dict) -> bytes:
    return (json.dumps(res, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def compact_pool(
    fhir_dir: Path,
    out_dir: Path,
    *,
    fmt: str = "ndjson-zst",
    shard_patients: int = 100_000,
    meta: dict | None = None,
) -> dict:
    """Normalize + compact a Synthea FHIR dir into a patient-grouped pool.

    Writes ``out_dir/data/pool-*.{ext}`` shards and ``out_dir/manifest.json``.
    Returns the manifest dict.
    """
    out = Path(out_dir)
    data_dir = out / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    if fmt == "ndjson-zst" and _zstd is None:  # graceful fallback
        fmt = "ndjson-gz"
    ext = _ext(fmt)

    shards: list[dict] = []
    raw_bytes = 0
    total_resources = 0
    n_patients = 0

    def _new_shard(idx: int):
        name = f"pool-{idx:04d}.{ext}"
        return name, _open_writer(data_dir / name, fmt)

    shard_idx = 0
    name, writer = _new_shard(shard_idx)
    shard_patients_written = 0
    shard_resources = 0
    for resources in read_patient_bundles(fhir_dir):
        if shard_patients_written >= shard_patients:
            writer.close()
            shards.append({
                "file": f"data/{name}", "patients": shard_patients_written,
                "resources": shard_resources,
                "stored_bytes": (data_dir / name).stat().st_size,
            })
            shard_idx += 1
            name, writer = _new_shard(shard_idx)
            shard_patients_written = 0
            shard_resources = 0
        for res in resources:
            chunk = _compact_line(res)
            writer.write(chunk)
            raw_bytes += len(chunk)
            shard_resources += 1
        n_patients += 1
        total_resources += len(resources)
        shard_patients_written += 1
    writer.close()
    shards.append({
        "file": f"data/{name}", "patients": shard_patients_written,
        "resources": shard_resources,
        "stored_bytes": (data_dir / name).stat().st_size,
    })

    # pool content hash: sha256 over the ordered per-shard file hashes
    shard_hashes = [sha256_file(data_dir / os.path.basename(s["file"])) for s in shards]
    pool_sha256 = hashlib.sha256("\n".join(shard_hashes).encode()).hexdigest()

    manifest = {
        "layout": POOL_LAYOUT,
        "format": fmt,
        "scale": n_patients,               # patients in the pool
        "total_resources": total_resources,
        "resources_per_patient": round(total_resources / n_patients, 2) if n_patients else 0,
        "raw_bytes": raw_bytes,
        "stored_bytes": sum(s["stored_bytes"] for s in shards),
        "shards": shards,
        "pool_sha256": pool_sha256,
        "source": dict(meta or {}),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


# ---- reading the pool back -------------------------------------------------
def iter_pool_patients(pool_dir: Path, manifest: dict) -> Iterator[list[str]]:
    """Yield each patient as a list of raw NDJSON lines (Patient line first).

    Boundaries are recovered by the streaming rule: a ``"resourceType":"Patient"``
    line starts a new patient. Shared by the profiler and the tiling expander.
    """
    pool_dir = Path(pool_dir)
    current: list[str] | None = None
    for shard in manifest["shards"]:
        with _open_shard(pool_dir / shard["file"]) as fh:
            for line in fh:
                line = line.rstrip("\n")
                if not line:
                    continue
                is_patient = line.find('"resourceType":"Patient"') != -1
                if is_patient:
                    if current is not None:
                        yield current
                    current = [line]
                elif current is not None:
                    current.append(line)
                # lines before the first Patient (shouldn't happen) are dropped
    if current is not None:
        yield current
