"""Engine snapshots: restore on a hit; erase, load, validate and save on a miss."""
from __future__ import annotations

import json

import pytest

from cqf_bench import snapshots
from cqf_bench.artifacts import resource_sha256
from cqf_bench.loading import EngineConfig

VOLUME = "engine-data"


class FakeDocker:
    """Volumes are dicts; a running engine owns VOLUME's contents."""

    def __init__(self):
        self.volumes = {VOLUME: {"rows": "stale"}}
        self.running = True
        self.image = "sha256:one"
        self.mounted = VOLUME
        self.calls = []
        self.fail_copy = False

    def __call__(self, args, stdin=None):
        self.calls.append(args)
        if args[0] == "inspect":
            return json.dumps([{"Image": self.image, "Config": {"Env": ["A=1"]}, "Mounts": [
                {"Type": "volume", "Name": self.mounted, "Destination": "/data"}]}])
        if args[0] in ("stop", "start"):
            self.running = args[0] == "start"
        elif args[:2] == ["volume", "ls"]:
            return "\n".join(v for v in self.volumes if v.startswith(snapshots.PREFIX))
        elif args[:2] == ["volume", "create"]:
            self.volumes[args[-1]] = {}
        elif args[:2] == ["volume", "rm"]:
            del self.volumes[args[-1]]
        elif args[0] == "run":
            return self._helper(args, stdin)
        return ""

    def _helper(self, args, stdin):
        names = [args[i + 1].split(":")[0] for i, a in enumerate(args) if a == "-v"]
        script = args[-1]
        if script.startswith("cat /snap"):
            return self.volumes[names[0]].get("snapshot.json", "")
        assert not self.running, "engine data must only be copied while the engine is stopped"
        if self.fail_copy:
            raise snapshots.SnapshotError("disk full")
        if "snapshot.tmp" in script:
            self.volumes[names[1]] = {"data": dict(self.volumes[names[0]]), "snapshot.json": stdin}
        elif len(names) == 2:
            self.volumes[names[1]] = dict(self.volumes[names[0]]["data"])
        else:
            self.volumes[names[0]] = {}
        return ""


class FakeAdapter:
    def __init__(self, docker, verified=True):
        self.docker, self.verified, self.loads = docker, verified, 0

    def prepare(self, _corpus, _manifest, _progress):
        assert self.docker.volumes[VOLUME] == {}, "a load must start from an empty engine"
        self.loads += 1
        self.docker.volumes[VOLUME] = {"rows": "loaded"}
        return {"resources": 1}

    def validate(self, _corpus, _manifest):
        return {"verified": self.verified, "reason": None if self.verified else "count mismatch"}


@pytest.fixture
def docker(monkeypatch):
    monkeypatch.setattr(snapshots, "_http", lambda *args, **kwargs: (200, {}, b"{}"))
    return FakeDocker()


def _cfg(**kwargs):
    kwargs.setdefault("snapshot", {"container": "engine", "volume": VOLUME})
    return EngineConfig(name="fake", base_url="http://stub", validation={"mode": "x"}, **kwargs)


def _prepare(docker, adapter, dataset="d1"):
    return snapshots.prepare(_cfg(), adapter, None, {"dataset_id": dataset, "scale": 1},
                             lambda *_: None, docker)


def test_first_run_loads_and_later_runs_restore_a_clean_copy(docker):
    adapter = FakeAdapter(docker)
    first = _prepare(docker, adapter)
    assert not first.get("reused") and first["snapshot"] in docker.volumes
    docker.volumes[VOLUME]["rows"] = "changed by a run"

    second = _prepare(docker, adapter)
    assert second["reused"] is True and adapter.loads == 1
    assert docker.volumes[VOLUME] == {"rows": "loaded"}
    assert docker.running


def test_other_dataset_image_or_environment_is_a_miss(docker):
    adapter = FakeAdapter(docker)
    _prepare(docker, adapter)
    _prepare(docker, adapter, dataset="d2")
    docker.image = "sha256:two"
    _prepare(docker, adapter)
    assert adapter.loads == 3


def test_unverified_load_is_not_saved(docker):
    with pytest.raises(snapshots.SnapshotError, match="count mismatch"):
        _prepare(docker, FakeAdapter(docker, verified=False))
    assert snapshots.list_snapshots(docker) == []


def test_interrupted_save_is_not_reused(docker):
    adapter = FakeAdapter(docker)
    name = _prepare(docker, adapter)["snapshot"]
    del docker.volumes[name]["snapshot.json"]
    assert not _prepare(docker, adapter).get("reused")
    assert "snapshot.json" in docker.volumes[name]


def test_failed_restore_leaves_the_engine_stopped(docker):
    _prepare(docker, FakeAdapter(docker))
    original = docker._helper

    def fail_on_restore(args, stdin):
        docker.fail_copy = not args[-1].startswith("cat /snap")
        return original(args, stdin)

    docker._helper = fail_on_restore
    with pytest.raises(snapshots.SnapshotError, match="disk full"):
        _prepare(docker, FakeAdapter(docker))
    assert docker.running is False


def test_never_erases_a_volume_the_container_does_not_mount(docker):
    docker.mounted = "something-else"
    with pytest.raises(snapshots.SnapshotError, match="does not mount"):
        snapshots.EngineSnapshots(_cfg(), docker).reset()
    assert docker.volumes[VOLUME] == {"rows": "stale"}


def test_engine_without_a_local_volume_is_refused(docker):
    with pytest.raises(snapshots.SnapshotError, match="snapshot.container"):
        snapshots.EngineSnapshots(_cfg(snapshot={}), docker)


def test_only_snapshots_can_be_deleted(docker):
    with pytest.raises(snapshots.SnapshotError, match="not a cqf-bench snapshot"):
        snapshots.delete_snapshot(VOLUME, docker)


def test_sample_checks_hash_the_first_patients(mini_pool):
    pool, manifest = mini_pool
    checks = snapshots.sample_content_checks(pool, manifest, limit=2)
    assert len(checks) == 2
    lines = [json.loads(line) for rtype, line in snapshots.iter_lines(pool, manifest)
             if rtype == "Patient"]
    assert checks[0] == {"path": f"Patient/{lines[0]['id']}", "sha256": resource_sha256(lines[0])}
