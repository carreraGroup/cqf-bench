"""Deterministic tiling expander.

Scales a compact Synthea reference pool (:mod:`cqf_bench.synthea`) up to an arbitrary
patient count by **tiling**: emitting ``k_tiles`` copies of every pool patient, with all
resource ids (and every intra-patient reference) rewritten per tile so each tile is a
distinct, referentially-consistent patient — while **predicate-relevant fields (codes,
values, dates) stay invariant**.

Because tiling is deterministic and predicate-preserving, and CQL measure queries are
per-patient, the answer key is composable::

    answer(k_tiles * pool) == k_tiles * answer(pool)

Tile 0 is the identity (original ids), so ``expand(pool, k_tiles=1)`` reproduces the pool
exactly and the pool's own answer key applies unchanged.

Emits an ``Iterator[bytes]`` of per-patient NDJSON blocks, so it feeds either the shard
writer (materialize, :func:`write_expanded_corpus`) or the loader adapters (stream).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterator

from .synthea import POOL_LAYOUT, _ext, _open_writer, _zstd, iter_pool_patients

EXPANDER_VERSION = "tile-v1"

# reference schemes we never rewrite (external/contained/absolute)
_OPAQUE_PREFIXES = ("urn:", "#", "http://", "https://")


def _new_id(old_id: str, tile: int, seed: int) -> str:
    """Deterministic per-(tile, id) uuid-shaped replacement id."""
    h = hashlib.blake2b(f"{seed}:{tile}:{old_id}".encode(), digest_size=16).hexdigest()
    return f"{h[0:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"


def _remap_reference(ref: str, idmap: dict[str, str]) -> str:
    """Rewrite a literal ``Type/id`` reference when its id is owned by this patient."""
    if ref.startswith(_OPAQUE_PREFIXES) or "?" in ref or "/" not in ref:
        return ref  # conditional / contained / absolute / non-literal → leave
    typ, _, rid = ref.rpartition("/")
    new = idmap.get(rid)
    return f"{typ}/{new}" if new is not None else ref


def _rewrite(node: object, idmap: dict[str, str]) -> None:
    """Recursively rewrite owned resource ids + intra-patient references in place."""
    if isinstance(node, dict):
        for key, val in node.items():
            if key == "id" and isinstance(val, str) and val in idmap:
                node[key] = idmap[val]
            elif key == "reference" and isinstance(val, str):
                node[key] = _remap_reference(val, idmap)
            else:
                _rewrite(val, idmap)
    elif isinstance(node, list):
        for item in node:
            _rewrite(item, idmap)


def expand_patient(lines: list[str], tile: int, seed: int) -> tuple[str, list[dict]]:
    """Return ``(base_pool_patient_id, resources)`` for one patient at one tile.

    ``base_pool_patient_id`` is the *pool* Patient id (stable across tiles) — the key the
    answer key is stored under. Tile 0 returns the resources unchanged.
    """
    resources = [json.loads(line) for line in lines]
    base_id = ""
    for res in resources:
        if res.get("resourceType") == "Patient":
            base_id = res.get("id", "")
            break
    if tile != 0:
        idmap = {
            res["id"]: _new_id(res["id"], tile, seed)
            for res in resources
            if isinstance(res.get("id"), str)
        }
        for res in resources:
            _rewrite(res, idmap)
    return base_id, resources


def _block(resources: list[dict]) -> bytes:
    return ("".join(
        json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n" for r in resources
    )).encode()


def iter_expanded_patients(
    pool_dir: Path, pool_manifest: dict, k_tiles: int, seed: int = 0,
) -> Iterator[bytes]:
    """Yield one NDJSON byte-block per expanded patient (tile-major order).

    Streams the pool once per tile (low memory), so K can be large.
    """
    for tile in range(k_tiles):
        for lines in iter_pool_patients(pool_dir, pool_manifest):
            _base, resources = expand_patient(lines, tile, seed)
            yield _block(resources)


def iter_expanded_with_base(
    pool_dir: Path, pool_manifest: dict, k_tiles: int, seed: int = 0,
) -> Iterator[tuple[str, int, list[dict]]]:
    """Like :func:`iter_expanded_patients` but yields ``(base_id, tile, resources)`` —
    used by the answer-key lookup (expanded patient → its pool patient's expected value).
    """
    for tile in range(k_tiles):
        for lines in iter_pool_patients(pool_dir, pool_manifest):
            base, resources = expand_patient(lines, tile, seed)
            yield base, tile, resources


def resolve_tiles(
    pool_scale: int, *, tiles: int | None = None,
    scale: int | None = None, patients: int | None = None,
) -> tuple[int, int | None]:
    """Turn a user request into ``(k_tiles, max_patients)``.

    ``--tiles K`` → whole copies. ``--scale N``/``--patients N`` → the fewest tiles that
    cover N, truncated to exactly N patients. This is the "generate at the scale you asked
    for" resolution — the user never thinks about pools or tiles.
    """
    target = scale if scale is not None else patients
    if tiles is not None:
        return max(1, tiles), None
    if target is not None:
        if target < 1:
            raise ValueError("target patient count must be >= 1")
        k = -(-target // pool_scale)  # ceil-div
        return max(1, k), target
    raise ValueError("one of tiles / scale / patients is required")


def iter_expanded_lines(
    pool_dir: Path, pool_manifest: dict, k_tiles: int,
    seed: int = 0, max_patients: int | None = None,
):
    """Yield ``(resourceType, ndjson_line)`` for the expanded corpus — the streaming
    source the loader consumes directly (no intermediate files)."""
    emitted = 0
    for _base, _tile, resources in iter_expanded_with_base(pool_dir, pool_manifest, k_tiles, seed):
        if max_patients is not None and emitted >= max_patients:
            return
        for res in resources:
            yield res["resourceType"], json.dumps(res, separators=(",", ":"), ensure_ascii=False)
        emitted += 1


def iter_expanded_patient_ids(
    pool_dir: Path, pool_manifest: dict, k_tiles: int,
    seed: int = 0, max_patients: int | None = None,
):
    """Yield ``(tiled_patient_id, base_pool_patient_id)`` without materializing resources.

    The runner uses this to address the exact patients the loader created (same
    ``pool``/``k``/``seed``): it evaluates ``$evaluate?subject=Patient/{tiled_id}`` and looks
    up the expected value under ``base_pool_patient_id`` in the answer key.
    """
    emitted = 0
    for tile in range(k_tiles):
        for lines in iter_pool_patients(pool_dir, pool_manifest):
            if max_patients is not None and emitted >= max_patients:
                return
            base_id = json.loads(lines[0]).get("id", "")
            tiled = base_id if tile == 0 else _new_id(base_id, tile, seed)
            yield tiled, base_id
            emitted += 1


def expanded_manifest(
    pool_manifest: dict, k_tiles: int, max_patients: int | None, seed: int,
) -> dict:
    """A lightweight (shard-less) manifest for a *streamed* expansion — carries the
    ``scale``/``total_resources`` the progress bar needs."""
    pool_scale = pool_manifest["scale"]
    pool_total = pool_manifest.get("total_resources", 0)
    scale = k_tiles * pool_scale
    if max_patients is not None:
        scale = min(scale, max_patients)
    total = round(pool_total * scale / pool_scale) if pool_scale else 0
    return {
        "layout": POOL_LAYOUT,
        "expander": EXPANDER_VERSION,
        "streamed": True,
        "scale": scale,
        "total_resources": total,
        "k_tiles": k_tiles,
        "seed": seed,
        "pool_sha256": pool_manifest.get("pool_sha256"),
        "source": pool_manifest.get("source", {}),
    }


def write_expanded_corpus(
    pool_dir: Path,
    pool_manifest: dict,
    out: Path,
    k_tiles: int,
    *,
    seed: int = 0,
    fmt: str = "ndjson-zst",
    shard_patients: int = 50_000,
) -> dict:
    """Materialize a ``k_tiles``× expanded corpus (patient-grouped NDJSON shards) + manifest.

    The output manifest is loader-compatible (``shards[].file`` + ``total_resources``), so
    the existing :mod:`cqf_bench.loading` adapters ingest it with no changes.
    """
    out = Path(out)
    data_dir = out / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    if fmt == "ndjson-zst" and _zstd is None:
        fmt = "ndjson-gz"
    ext = _ext(fmt)

    shards: list[dict] = []
    raw_bytes = 0
    total_resources = 0
    n_patients = 0
    shard_idx = 0
    patients = iter_expanded_patients(pool_dir, pool_manifest, k_tiles, seed)
    exhausted = False
    while not exhausted:
        name = f"patients-{shard_idx:04d}.{ext}"
        writer = _open_writer(data_dir / name, fmt)
        sub = 0
        try:
            for block in patients:
                writer.write(block)
                raw_bytes += len(block)
                total_resources += block.count(b"\n")
                sub += 1
                if sub >= shard_patients:
                    break
            else:
                exhausted = True
        finally:
            writer.close()
        if sub == 0:  # nothing written (e.g. empty pool) — drop empty shard
            (data_dir / name).unlink(missing_ok=True)
            break
        shards.append({
            "file": f"data/{name}", "patients": sub,
            "stored_bytes": (data_dir / name).stat().st_size,
        })
        n_patients += sub
        shard_idx += 1

    manifest = {
        "layout": POOL_LAYOUT,
        "expander": EXPANDER_VERSION,
        "format": fmt,
        "scale": n_patients,
        "total_resources": total_resources,
        "k_tiles": k_tiles,
        "seed": seed,
        "raw_bytes": raw_bytes,
        "stored_bytes": sum(s["stored_bytes"] for s in shards),
        "shards": shards,
        "pool_sha256": pool_manifest.get("pool_sha256"),
        "source": pool_manifest.get("source", {}),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
