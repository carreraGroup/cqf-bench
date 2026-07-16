"""Reference-pool resolution + fetch (hash-pinned artifacts).

`resolve_pool(spec)` turns a tier name (``tiny``/``standard``/``blaze``) or an explicit pool
directory into a local pool path, downloading + sha256-verifying + caching a hosted tier on
first use. The corpus never lives in git beyond the small `tiny` pool — larger tiers are
fetched like TPC-H's validation data (or ML model weights), keeping the repo lean.
"""
from __future__ import annotations

import hashlib
import tarfile
import urllib.request
from pathlib import Path

import yaml

from .synthea import sha256_file

DEFAULT_REGISTRY = Path("bench/pools/registry.yaml")
DEFAULT_CACHE = Path.home() / ".cache" / "cqf-bench" / "pools"


def load_registry(path: Path = DEFAULT_REGISTRY) -> dict:
    return yaml.safe_load(Path(path).read_text())


def _is_pool_dir(p: Path) -> bool:
    return (p / "manifest.json").exists()


def _verify_pool_sha(pool_dir: Path, expected: str) -> None:
    import json
    got = json.loads((pool_dir / "manifest.json").read_text()).get("pool_sha256")
    if expected and got != expected:
        raise RuntimeError(f"pool content hash mismatch: manifest {got} != registry {expected}")


def resolve_pool(
    spec: str,
    *,
    registry_path: Path = DEFAULT_REGISTRY,
    cache_dir: Path = DEFAULT_CACHE,
) -> Path:
    """Resolve a tier name or a pool directory path to a local pool directory."""
    # An explicit, already-present pool directory wins.
    p = Path(spec)
    if _is_pool_dir(p):
        return p

    registry = load_registry(registry_path)
    entry = (registry.get("pools") or {}).get(spec)
    if entry is None:
        raise KeyError(
            f"unknown pool tier '{spec}' (known: {', '.join((registry.get('pools') or {}))}); "
            f"or pass a pool directory containing manifest.json"
        )

    if entry.get("location") == "git":
        pool = Path(entry["path"])
        if not _is_pool_dir(pool):
            raise FileNotFoundError(f"in-repo pool '{spec}' not found at {pool}")
        _verify_pool_sha(pool, entry.get("pool_sha256", ""))
        return pool

    # Hosted tier: download the tarball, verify, extract, cache.
    if not entry.get("published", False) or not entry.get("url"):
        raise RuntimeError(
            f"pool tier '{spec}' is not published yet — see bench/pools/registry.yaml "
            f"(a maintainer must upload the artifact and fill url + hashes)"
        )
    cache_dir = Path(cache_dir)
    dest = cache_dir / spec
    if _is_pool_dir(dest):
        _verify_pool_sha(dest, entry.get("pool_sha256", ""))
        return dest

    cache_dir.mkdir(parents=True, exist_ok=True)
    archive = cache_dir / f"{spec}.tar.zst"
    _download(entry["url"], archive)
    if entry.get("archive_sha256"):
        got = sha256_file(archive)
        if got != entry["archive_sha256"]:
            archive.unlink(missing_ok=True)
            raise RuntimeError(f"archive hash mismatch for '{spec}': {got} != {entry['archive_sha256']}")
    _extract(archive, dest)
    _verify_pool_sha(dest, entry.get("pool_sha256", ""))
    return dest


def _download(url: str, dest: Path) -> None:
    with urllib.request.urlopen(url, timeout=300) as r, open(dest, "wb") as fh:
        while chunk := r.read(1 << 20):
            fh.write(chunk)


def _extract(archive: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    # .tar.zst → decompress with zstandard then untar; .tar.gz handled by tarfile directly.
    if archive.name.endswith(".tar.zst"):
        import io

        import zstandard
        with open(archive, "rb") as fh:
            data = zstandard.ZstdDecompressor().stream_reader(fh).read()
        with tarfile.open(fileobj=io.BytesIO(data)) as tf:
            _safe_extract(tf, dest)
    else:
        with tarfile.open(archive) as tf:
            _safe_extract(tf, dest)


def _safe_extract(tf: tarfile.TarFile, dest: Path) -> None:
    dest = dest.resolve()
    for member in tf.getmembers():
        target = (dest / member.name).resolve()
        if not str(target).startswith(str(dest)):
            raise RuntimeError(f"unsafe path in archive: {member.name}")
    tf.extractall(dest)
