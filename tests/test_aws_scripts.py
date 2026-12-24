"""AWS script safety, checked with stub commands. Nothing here contacts AWS."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import tarfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
AWS = ROOT / "scripts" / "aws"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


def _stub(bin_dir: Path, name: str, body: str = "exit 0") -> None:
    path = bin_dir / name
    path.write_text(f'#!/bin/sh\necho "{name} $*" >> "$CALLS"\n{body}\n')
    path.chmod(0o755)


@pytest.fixture
def env(tmp_path):
    bin_dir = tmp_path / "bin"
    units = tmp_path / "units"
    bin_dir.mkdir()
    units.mkdir()
    # Every command the generated boot script could use to change this machine is a stub.
    for name in ("aws", "shutdown", "systemctl", "dnf", "rm", "mkdir", "tar", "bash"):
        _stub(bin_dir, name)
    return {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "TMPDIR": str(tmp_path),
            "CALLS": str(tmp_path / "calls"), "CQF_BENCH_UNIT_DIR": str(units)}


def _launch(env, *extra):
    return subprocess.run(
        [shutil.which("bash"), str(AWS / "launch_ec2_benchmark.sh"), "--bucket", "b",
         "--prefix", "p", "--region", "r", "--ami-id", "ami", "--subnet-id", "s",
         "--security-group-id", "sg", "--iam-instance-profile-name", "i",
         "--instance-type", "m7i.large", "--engine", "hapi-cqf-ruler", "--scales", "1",
         "--dry-run", *extra],
        env=env, capture_output=True, text=True)


def _user_data(env, *extra) -> Path:
    result = _launch(env, *extra)
    assert result.returncode == 0, result.stderr
    assert "--instance-initiated-shutdown-behavior terminate" in result.stdout
    return next(Path(env["TMPDIR"]).glob("cqf-bench-user-data.*"))


def _calls(env) -> list[str]:
    path = Path(env["CALLS"])
    return path.read_text().splitlines() if path.exists() else []


def _boot(env, script: Path) -> subprocess.CompletedProcess:
    # The boot script ends in `cd /opt/cqf-bench`, which must not depend on this machine.
    script.write_text(script.read_text().replace("cd /opt/cqf-bench\n", "cd /\n"))
    return subprocess.run([shutil.which("bash"), str(script)], env=env,
                          capture_output=True, text=True)


@pytest.mark.parametrize("broken", [None, "systemctl", "dnf", "aws", "tar", "bash"])
def test_instance_shuts_down_however_the_run_ends(env, tmp_path, broken):
    script = _user_data(env, "--max-runtime-hours", "3")
    Path(env["CALLS"]).write_text("")
    if broken:
        _stub(tmp_path / "bin", broken, "exit 1")
    result = _boot(env, script)
    assert (result.returncode == 0) is (broken is None)
    calls = _calls(env)
    assert calls[0].startswith("shutdown -h +180")  # the deadline comes before any work
    assert calls[-1] == "shutdown -h now"


def test_reboot_guard_is_installed(env):
    assert _boot(env, _user_data(env)).returncode == 0
    unit = Path(env["CQF_BENCH_UNIT_DIR"]) / "cqf-bench-reboot-guard.service"
    assert "ExecStart=/usr/bin/systemctl poweroff" in unit.read_text()
    assert "systemctl enable cqf-bench-reboot-guard.service" in _calls(env)


def test_hung_run_has_a_deadline_and_termination_shuts_down(env, tmp_path):
    _stub(tmp_path / "bin", "bash", "exec sleep 30")  # stands in for a hung benchmark
    script = _user_data(env)
    script.write_text(script.read_text().replace("cd /opt/cqf-bench\n", "cd /\n"))
    proc = subprocess.Popen([shutil.which("bash"), str(script)], env=env,
                            start_new_session=True)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if any(c.startswith("bash ") for c in _calls(env)):
            break
        time.sleep(0.05)
    assert any(c.startswith("shutdown -h +720") for c in _calls(env))
    os.killpg(proc.pid, signal.SIGTERM)
    proc.wait(timeout=10)
    assert _calls(env)[-1] == "shutdown -h now"


@pytest.mark.parametrize("hours", ["0", "169", "1.5", "", "forever"])
def test_deadline_cannot_be_disabled(env, hours):
    result = _launch(env, "--max-runtime-hours", hours)
    assert result.returncode != 0 and "--max-runtime-hours" in result.stderr


def test_upload_contains_tracked_files_only(tmp_path):
    repo = tmp_path / "checkout"
    (repo / "scripts" / "aws").mkdir(parents=True)
    (repo / "bench" / "config").mkdir(parents=True)
    shutil.copy(AWS / "upload_benchmark_assets.sh", repo / "scripts" / "aws")
    (repo / "tracked.txt").write_text("committed")
    (repo / ".gitignore").write_text(".env\nbench/config/local.engines.yaml\n")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
        subprocess.run([*git, *args], check=True)
    (repo / "tracked.txt").write_text("edited")
    for secret in (".env", "bench/config/local.engines.yaml", "untracked-token.txt"):
        (repo / secret).write_text("SECRET")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _stub(bin_dir, "aws", f'cp "$3" "{tmp_path}/uploaded.tar.gz"')
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "CALLS": os.devnull,
           "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    subprocess.run(["bash", str(repo / "scripts/aws/upload_benchmark_assets.sh"),
                    "--bucket", "b", "--prefix", "p", "--region", "r"], env=env, check=True)
    with tarfile.open(tmp_path / "uploaded.tar.gz") as tf:
        files = {m.name: tf.extractfile(m).read() for m in tf.getmembers() if m.isfile()}
    assert set(files) == {"cqf-bench/.gitignore", "cqf-bench/tracked.txt",
                          "cqf-bench/scripts/aws/upload_benchmark_assets.sh"}
    assert files["cqf-bench/tracked.txt"] == b"edited"  # uncommitted edits still ship
