import subprocess
from pathlib import Path

import pytest

from velindeploy.config import load_config
from velindeploy.inspect import backup_lines, doctor_checks, incoming_lines, read_release_log, status_lines
from velindeploy.pipeline import Pipeline
from velindeploy.runner import CommandError
from velindeploy.state import DeployState, ReleaseRecord, StateStore


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def git_project(tmp_path: Path) -> Path:
    remote = tmp_path / "remote.git"
    remote.mkdir()
    _git(remote, "init", "--bare", "--initial-branch=main")

    work = tmp_path / "app"
    work.mkdir()
    _git(work, "init", "--initial-branch=main")
    _git(work, "config", "user.name", "Velin Test")
    _git(work, "config", "user.email", "test@example.com")
    (work / "scripts").mkdir()
    script = work / "scripts" / "deploy-production.sh"
    script.write_text("#!/bin/bash\nexit 0\n")
    script.chmod(0o755)
    (work / "README.md").write_text("one\n")
    _git(work, "add", "README.md", "scripts/deploy-production.sh")
    _git(work, "commit", "-m", "initial")
    _git(work, "branch", "-M", "main")
    _git(work, "remote", "add", "origin", str(remote))
    _git(work, "push", "-u", "origin", "main")

    (work / ".velin-deploy.yml").write_text(
        f"""
name: test-app
path: {work}
git:
  remote: origin
  branch: main
backup:
  enabled: true
  dir: {tmp_path / "backups"}
  keep: 3
deploy:
  script: scripts/deploy-production.sh
health:
  url: http://127.0.0.1/up
  retries: 1
"""
    )
    return work


def test_status_shows_commit_and_branch(git_project: Path) -> None:
    lines = status_lines(load_config(git_project))
    joined = "\n".join(lines)
    assert "branch\tmain" in joined
    assert "project\ttest-app" in joined
    assert "lock\tfree" in joined


def test_doctor_passes_for_ready_project(git_project: Path) -> None:
    checks = doctor_checks(load_config(git_project))
    failed = [check.name for check in checks if not check.ok]
    assert failed == []


def test_doctor_fails_without_health_url(git_project: Path) -> None:
    config_path = git_project / ".velin-deploy.yml"
    config_path.write_text(config_path.read_text().replace("url: http://127.0.0.1/up", 'url: ""'))
    checks = {check.name: check for check in doctor_checks(load_config(git_project))}
    assert checks["health-url"].ok is False


def test_diff_lists_incoming_commit(git_project: Path, tmp_path: Path) -> None:
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", str(tmp_path / "remote.git"), str(clone))
    _git(clone, "config", "user.name", "Velin Test")
    _git(clone, "config", "user.email", "test@example.com")
    (clone / "README.md").write_text("two\n")
    _git(clone, "add", "README.md")
    _git(clone, "commit", "-m", "incoming change")
    _git(clone, "push", "origin", "HEAD:main")

    lines = incoming_lines(load_config(git_project))
    assert any("incoming change" in line for line in lines)
    head = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=git_project,
        check=True,
        capture_output=True,
        text=True,
    )
    assert head.stdout.strip() == "main"
    readme = (git_project / "README.md").read_text()
    assert readme == "one\n"


def test_logs_and_backups(git_project: Path, tmp_path: Path) -> None:
    cfg = load_config(git_project)
    log_dir = cfg.state_dir / "logs"
    log_dir.mkdir(parents=True)
    log_path = log_dir / "run-1.log"
    log_path.write_text("deploy ok\n")
    StateStore(cfg.state_file).save(
        DeployState(
            history=[
                ReleaseRecord(
                    id="run-1",
                    sha="abc1234",
                    status="success",
                    started_at="t",
                    log_path=str(log_path),
                )
            ]
        )
    )
    assert "deploy ok" in read_release_log(cfg)

    backup_dir = tmp_path / "backups" / "test-app"
    backup_dir.mkdir(parents=True)
    archive = backup_dir / "20261221-120000.tar.gz"
    archive.write_bytes(b"backup")
    lines = backup_lines(cfg)
    assert any(str(archive) in line for line in lines)


def test_rollback_requires_confirm(git_project: Path) -> None:
    pipe = Pipeline(load_config(git_project))
    with pytest.raises(CommandError, match="--confirm"):
        pipe.rollback(confirm=False)


def test_rollback_runs_with_confirm(git_project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = load_config(git_project)
    archive = git_project / "snap.tar.gz"
    archive.write_text("x")
    StateStore(cfg.state_file).save(
        DeployState(previous_sha="abc1234", current_backup=str(archive))
    )
    monkeypatch.setattr("velindeploy.pipeline.restore_backup", lambda *_args, **_kwargs: None)
    monkeypatch.setattr("velindeploy.pipeline.git_reset_hard", lambda *_args, **_kwargs: None)
    monkeypatch.setattr("velindeploy.pipeline.health_check", lambda *_args, **_kwargs: None)
    monkeypatch.setattr("velindeploy.pipeline.send_notification", lambda *_args, **_kwargs: None)

    record = Pipeline(cfg).rollback(confirm=True)
    assert record.status == "rolled_back"
