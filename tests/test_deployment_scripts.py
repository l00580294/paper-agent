"""Smoke tests for the host deployment wrappers (no Docker daemon or real mount required)."""
import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _fake_command(directory: Path, name: str, body: str) -> None:
    path = directory / name
    path.write_text("#!/usr/bin/env bash\nset -e\n" + body)
    path.chmod(0o755)


def test_deployment_wrappers_have_valid_bash_syntax():
    for script in ("scripts/run_nightly.sh", "scripts/run_backup.sh"):
        result = subprocess.run(
            ["bash", "-n", str(ROOT / script)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr


def test_run_nightly_passes_original_schedule_to_compose(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    capture = tmp_path / "docker-args.txt"
    _fake_command(fake_bin, "flock", '[[ "$1" == "-x" ]] || exit 91\nshift 2\nexec "$@"\n')
    _fake_command(fake_bin, "docker", 'printf "%s\\n" "$@" > "$CAPTURE_FILE"\n')

    scheduled_at = "2026-12-26T02:00:00Z"
    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["CAPTURE_FILE"] = str(capture)
    env["NIGHTLY_LOCK_FILE"] = str(tmp_path / "nightly.lock")
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/run_nightly.sh"), scheduled_at],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    args = capture.read_text()
    assert "CRAWL_SCHEDULED_AT=2026-12-26T02:00:00Z" in args
    assert "scripts/nightly_crawl.py" in args


def test_run_backup_refuses_unmounted_backup_disk(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _fake_command(fake_bin, "mountpoint", 'exit 1\n')

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["BACKUP_MOUNT"] = str(tmp_path / "not-mounted")
    env["BACKUP_HOST_DIR"] = str(tmp_path / "not-mounted" / "paper-agent")
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/run_backup.sh")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "backup disk is not mounted" in result.stderr


def test_run_backup_refuses_destination_outside_backup_mount(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    _fake_command(fake_bin, "mountpoint", 'exit 0\n')
    mount = tmp_path / "backup-disk"
    mount.mkdir()
    outside = tmp_path / "local-backup"
    outside.mkdir()

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["BACKUP_MOUNT"] = str(mount)
    env["BACKUP_HOST_DIR"] = str(outside)
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/run_backup.sh")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "outside BACKUP_MOUNT" in result.stderr


def test_crontab_example_uses_valid_cron_environment_and_job_lines():
    cron_path = ROOT / "deploy/crontab.example"
    lines = [
        line.strip()
        for line in cron_path.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    assert not any(line.startswith("export ") for line in lines)
    assignments = [line for line in lines if "=" in line and len(line.split()) == 1]
    jobs = [line for line in lines if line not in assignments]
    assert "CRON_TZ=UTC" in assignments
    assert any(line.startswith("BACKUP_MOUNT=") for line in assignments)
    assert any(line.startswith("BACKUP_HOST_DIR=") for line in assignments)
    assert len(jobs) == 2
    assert all(len(line.split(maxsplit=5)) == 6 for line in jobs)
    assert all(r"\%" in line for line in jobs if "date -u" in line)
