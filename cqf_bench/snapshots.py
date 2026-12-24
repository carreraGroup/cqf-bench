"""Reusable engine state: load once, then restore a copy of the data volume per run.

Loading is dominated by the engine, so the reusable unit is the engine's own Docker volume.
The mechanism is engine-neutral: an engine opts in with a ``snapshot`` block naming its
container and data volume. It needs a local Docker daemon and an engine that persists
everything to that one volume; hosted or in-memory engines cannot use it.

Each snapshot is itself a Docker volume, named after the target identity::

    /data           the engine volume's contents
    /snapshot.json  written last, so an interrupted copy is never mistaken for a snapshot
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from . import lifecycle
from .artifacts import resource_sha256
from .loading import REQUEST_FAILURES, EngineConfig, LoadAdapter, ProgressCb, _http, iter_lines

SNAPSHOT_SCHEMA = "cqf-bench-snapshot-v1"
PREFIX = "cqf-bench-snapshot-"
LABEL = "org.cqf-bench.snapshot"
DEFAULT_HELPER_IMAGE = "busybox:1.37"


class SnapshotError(RuntimeError):
    """Raised when engine state cannot be safely saved, restored or reset."""


def _docker(args: list[str], stdin: str | None = None) -> str:
    try:
        done = subprocess.run(["docker", *args], input=stdin, capture_output=True, text=True)
    except FileNotFoundError as exc:
        raise SnapshotError("snapshots need the docker command on this machine") from exc
    if done.returncode:
        raise SnapshotError(f"docker {args[0]} failed: {done.stderr.strip()[:300]}")
    return done.stdout


def list_snapshots(docker: Callable = _docker) -> list[str]:
    return sorted(docker(["volume", "ls", "-q", "--filter", f"label={LABEL}"]).split())


def delete_snapshot(name: str, docker: Callable = _docker) -> None:
    if name not in list_snapshots(docker):
        raise SnapshotError(f"not a cqf-bench snapshot: {name}")
    docker(["volume", "rm", name])


class EngineSnapshots:
    """Save, restore and reset the data volume of one locally run engine."""

    def __init__(self, cfg: EngineConfig, docker: Callable = _docker):
        spec = cfg.snapshot or {}
        self.container = spec.get("container")
        self.volume = spec.get("volume")
        if not self.container or not self.volume:
            raise SnapshotError(
                f"engine {cfg.name} has no snapshot.container and snapshot.volume; snapshots "
                "only work for engines run locally in Docker with a named data volume")
        if self.volume.startswith(PREFIX):
            raise SnapshotError(f"snapshot.volume must be the engine's own volume: {self.volume}")
        self.cfg = cfg
        self.helper_image = spec.get("helper_image", DEFAULT_HELPER_IMAGE)
        self.ready_path = spec.get("ready_path", cfg.fhir_base_path + "/metadata")
        self.ready_timeout = float(spec.get("ready_timeout_seconds", 300))
        self.stop_timeout = int(spec.get("stop_timeout_seconds", 120))
        self.docker = docker

    # -- identity --
    def runtime_identity(self) -> str:
        """Fingerprint the image and environment, and check the container owns the volume."""
        info = json.loads(self.docker(["inspect", "--type", "container", self.container]))[0]
        mounts = [m for m in info.get("Mounts", [])
                  if m.get("Type") == "volume" and m.get("Name") == self.volume]
        if not mounts:
            raise SnapshotError(
                f"container {self.container} does not mount the volume {self.volume}")
        semantic = {"image": info["Image"], "env": sorted(info["Config"].get("Env") or []),
                    "path": mounts[0]["Destination"]}
        return hashlib.sha256(json.dumps(semantic, sort_keys=True).encode()).hexdigest()

    @staticmethod
    def name_for(target_id: str) -> str:
        return PREFIX + target_id[:32]

    # -- container control --
    def _stop(self) -> None:
        self.docker(["stop", "-t", str(self.stop_timeout), self.container])
        others = self.docker(["ps", "-q", "--filter", f"volume={self.volume}"]).split()
        if others:
            raise SnapshotError(f"volume {self.volume} is in use by another running container")

    def _start(self) -> None:
        self.docker(["start", self.container])
        url = self.cfg.base_url + self.ready_path
        deadline = time.monotonic() + self.ready_timeout
        while time.monotonic() < deadline:
            try:
                status, _, _ = _http("GET", url, headers=self.cfg.headers, timeout=10)
                if 200 <= status < 300:
                    return
            except REQUEST_FAILURES:
                pass
            time.sleep(1)
        raise SnapshotError(f"{self.container} was not ready at {url} "
                            f"within {self.ready_timeout:.0f}s")

    def _helper(self, mounts: list[str], script: str, stdin: str | None = None) -> str:
        volumes = [arg for mount in mounts for arg in ("-v", mount)]
        return self.docker(["run", "--rm", "-i", "--network", "none", *volumes,
                            self.helper_image, "sh", "-ec", script], stdin)

    # -- operations --
    def find(self, target_id: str) -> dict[str, Any] | None:
        """Return a complete snapshot's manifest, or None."""
        name = self.name_for(target_id)
        if name not in list_snapshots(self.docker):
            return None
        raw = self._helper([f"{name}:/snap:ro"], "cat /snap/snapshot.json 2>/dev/null || true")
        try:
            manifest = json.loads(raw)
        except ValueError:
            return None  # interrupted save
        if manifest.get("schema") != SNAPSHOT_SCHEMA or manifest.get("target_id") != target_id:
            return None
        return manifest

    def save(self, target_id: str, manifest: dict[str, Any]) -> str:
        """Copy the stopped engine's volume into a new snapshot, then restart the engine."""
        name = self.name_for(target_id)
        self._stop()
        try:
            if name in list_snapshots(self.docker):  # left over from an interrupted save
                delete_snapshot(name, self.docker)
            self.docker(["volume", "create", "--label", f"{LABEL}={self.cfg.name}", name])
            doc = {**manifest, "schema": SNAPSHOT_SCHEMA, "target_id": target_id}
            self._helper([f"{self.volume}:/from:ro", f"{name}:/snap"],
                         "mkdir /snap/data; cp -a /from/. /snap/data/; sync; "
                         "cat > /snap/snapshot.tmp; mv /snap/snapshot.tmp /snap/snapshot.json",
                         json.dumps(doc))
        finally:
            self._start()
        return name

    def restore(self, target_id: str) -> None:
        """Replace the engine's data with the snapshot. A failed copy leaves it stopped."""
        self._stop()
        self._helper([f"{self.name_for(target_id)}:/snap:ro", f"{self.volume}:/to"],
                     "find /to -mindepth 1 -delete; cp -a /snap/data/. /to/")
        self._start()

    def reset(self) -> None:
        """Unload: erase the engine's data volume and start it empty."""
        self.runtime_identity()  # refuse to erase a volume this container does not mount
        self._stop()
        self._helper([f"{self.volume}:/to"], "find /to -mindepth 1 -delete")
        self._start()


def sample_content_checks(corpus_dir: Path, manifest: dict, limit: int = 3) -> list[dict]:
    """Content checks for the first few patients of a dataset."""
    checks = []
    for rtype, line in iter_lines(corpus_dir, manifest):
        if rtype == "Patient":
            resource = json.loads(line)
            checks.append({"path": f"Patient/{resource['id']}",
                           "sha256": resource_sha256(resource)})
            if len(checks) == limit:
                break
    return checks


def prepare(cfg: EngineConfig, adapter: LoadAdapter, corpus_dir: Path, manifest: dict,
            progress: ProgressCb, docker: Callable = _docker) -> dict[str, Any]:
    """Leave the engine holding exactly this dataset, restoring a snapshot if one exists.

    Without a snapshot, the volume is erased, loaded, validated and saved. Either way the
    engine has just restarted, so every run begins from the same state.
    """
    store = EngineSnapshots(cfg, docker)
    if not cfg.validation:
        cfg.validation = {"mode": "fhir-counts+content",
                          "checks": sample_content_checks(corpus_dir, manifest)}
    target_id, _ = lifecycle.target_identity(
        dataset_id=manifest["dataset_id"], engine=cfg.name,
        engine_version=f"{cfg.version}@{store.runtime_identity()}",
        config=cfg.target_config or {"adapter": cfg.adapter, "load": cfg.load},
        storage_identity=cfg.storage_identity or f"docker-volume:{store.volume}",
    )

    def validate() -> dict:
        verification = adapter.validate(corpus_dir, manifest)
        if not verification.get("verified"):
            raise SnapshotError(f"engine data failed validation: {verification.get('reason')}")
        return verification

    progress(0, "checking snapshot")
    if store.find(target_id) is not None:
        progress(0, "restoring")
        store.restore(target_id)
        progress(0, "validating")
        return {"reused": True, "target_id": target_id, "verification": validate()}

    progress(0, "resetting")
    store.reset()
    stats = adapter.prepare(corpus_dir, manifest, progress)
    progress(0, "validating")
    verification = validate()
    progress(0, "saving snapshot")
    name = store.save(target_id, {"engine": cfg.name, "dataset_id": manifest["dataset_id"],
                                  "scale": manifest.get("scale"), "verification": verification})
    return {**stats, "target_id": target_id, "snapshot": name, "verification": verification}
