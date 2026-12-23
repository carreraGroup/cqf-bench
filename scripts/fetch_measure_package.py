#!/usr/bin/env python3
"""Fetch an official CMS/MADIE measure package into a private local cache.

The repository is intentionally not vendored into cqf-bench. The checkout is
placed in a user cache, pinned to an immutable Git commit, and described by a
small fetch manifest so experiments can record exactly what was used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_REPO = "https://github.com/cqframework/dqm-content-cms-2025.git"
DEFAULT_REF = "main"
DEFAULT_MEASURE = "CMS153FHIRChlamydiaScreening"


def run(*args: str, cwd: Path | None = None) -> str:
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def resolve_revision(repo: str, ref: str) -> str:
    if len(ref) == 40 and all(c in "0123456789abcdef" for c in ref.lower()):
        return ref.lower()
    output = run("git", "ls-remote", repo, f"refs/heads/{ref}")
    if not output:
        raise SystemExit(f"could not resolve branch {ref!r} from {repo}")
    revision = output.split()[0]
    if len(revision) != 40:
        raise SystemExit(f"remote returned an invalid revision for {ref!r}")
    return revision


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=DEFAULT_REPO, help="official CMS/MADIE Git repository")
    ap.add_argument("--ref", default=DEFAULT_REF, help="branch name or 40-hex commit")
    ap.add_argument("--measure", default=DEFAULT_MEASURE,
                    help="measure directory/resource stem to locate")
    ap.add_argument("--cache-dir", type=Path,
                    default=Path.home() / ".cache" / "cqf-bench" / "measure-pilots")
    args = ap.parse_args()

    revision = resolve_revision(args.repo, args.ref)
    repo_name = args.repo.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
    destination = args.cache_dir / repo_name / revision
    checkout = destination / "source"
    metadata_path = destination / "fetch-manifest.json"

    if not checkout.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="cqf-measure-fetch-") as tmp:
            staging = Path(tmp) / "source"
            subprocess.run(["git", "clone", "--filter=blob:none", "--no-checkout",
                            args.repo, str(staging)], check=True)
            subprocess.run(["git", "checkout", "--detach", revision], cwd=staging, check=True)
            shutil.move(str(staging), str(checkout))

    measure_resource = checkout / "input" / "resources" / "measure" / f"{args.measure}.json"
    measure_tests = checkout / "input" / "tests" / "measure" / args.measure
    license_path = checkout / "LICENSE"
    if not measure_resource.is_file():
        raise SystemExit(f"measure resource not found: {measure_resource}")

    manifest = {
        "schema": "cqf-bench-measure-fetch-v1",
        "repository": args.repo,
        "revision": revision,
        "measure_id": args.measure,
        "checkout": str(checkout),
        "measure_resource": str(measure_resource),
        "test_cases": str(measure_tests),
        "license": str(license_path),
        "license_sha256": sha256(license_path) if license_path.is_file() else None,
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    metadata_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"package: {args.measure}")
    print(f"revision: {revision}")
    print(f"checkout: {checkout}")
    print(f"measure: {measure_resource}")
    print(f"test cases: {measure_tests if measure_tests.is_dir() else 'not found'}")
    print(f"fetch manifest: {metadata_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
