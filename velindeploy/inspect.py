from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from velindeploy.backup import backup_dir_for, list_backups
from velindeploy.config import ProjectConfig
from velindeploy.runner import (
    CommandError,
    git_current_branch,
    git_current_sha,
    git_incoming_commits,
    git_ref_exists,
    git_remote_url,
)
from velindeploy.state import StateStore


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str


def format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def status_lines(cfg: ProjectConfig) -> list[str]:
    state = StateStore(cfg.state_file).load()
    sha = git_current_sha(cfg.path)
    branch = git_current_branch(cfg.path)
    last = state.history[-1] if state.history else None
    lock = "locked" if cfg.lock_file.exists() else "free"
    backup = state.current_backup or "-"
    lines = [
        f"project\t{cfg.name}",
        f"path\t{cfg.path}",
        f"branch\t{branch}",
        f"commit\t{sha}",
        f"lock\t{lock}",
        f"backup\t{backup}",
    ]
    if last:
        lines.append(f"release\t{last.id}\t{last.status}\t{last.sha[:8]}\t{last.started_at}")
    else:
        lines.append("release\t-")
    return lines


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".velin-deploy-write-test"
        probe.write_text("ok\n")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def doctor_checks(cfg: ProjectConfig) -> list[CheckResult]:
    checks: list[CheckResult] = []
    git_dir = cfg.path / ".git"
    checks.append(CheckResult("git", git_dir.exists(), str(git_dir) if git_dir.exists() else "kein Git-Repository"))

    try:
        remote_url = git_remote_url(cfg.path, cfg.git.remote)
        checks.append(CheckResult("remote", True, f"{cfg.git.remote} {remote_url}"))
    except CommandError as exc:
        checks.append(CheckResult("remote", False, str(exc).splitlines()[0]))

    local_branch = git_ref_exists(cfg.path, f"refs/heads/{cfg.git.branch}")
    remote_branch = git_ref_exists(cfg.path, f"refs/remotes/{cfg.git.remote}/{cfg.git.branch}")
    branch_ok = local_branch or remote_branch
    checks.append(
        CheckResult(
            "branch",
            branch_ok,
            cfg.git.branch if branch_ok else f"Branch {cfg.git.branch} fehlt",
        )
    )

    script = cfg.path / cfg.deploy.script
    checks.append(
        CheckResult(
            "deploy-script",
            script.is_file(),
            str(script) if script.is_file() else f"fehlt: {script}",
        )
    )

    backup_dir = backup_dir_for(cfg)
    backup_ok = _writable(backup_dir) if cfg.backup.enabled else True
    checks.append(
        CheckResult(
            "backup-dir",
            backup_ok,
            str(backup_dir) if backup_ok else f"nicht beschreibbar: {backup_dir}",
        )
    )

    health_ok = bool(cfg.health.url.strip())
    checks.append(
        CheckResult(
            "health-url",
            health_ok,
            cfg.health.url if health_ok else "health.url fehlt",
        )
    )

    if not cfg.lock_file.exists():
        checks.append(CheckResult("lock", True, "frei"))
    elif lock_pid_running(cfg.lock_file):
        checks.append(CheckResult("lock", False, f"Deploy läuft: {cfg.lock_file}"))
    else:
        checks.append(CheckResult("lock", False, f"verwaister Lock: {cfg.lock_file}"))

    state_ok = _writable(cfg.state_dir)
    checks.append(
        CheckResult(
            "write",
            state_ok,
            str(cfg.state_dir) if state_ok else f"nicht beschreibbar: {cfg.state_dir}",
        )
    )
    return checks


def incoming_lines(cfg: ProjectConfig) -> list[str]:
    commits = git_incoming_commits(cfg.path, cfg.git.remote, cfg.git.branch)
    if not commits:
        return ["No incoming commits"]
    return commits


def read_release_log(cfg: ProjectConfig, release_id: str | None = None) -> str:
    state = StateStore(cfg.state_file).load()
    record = None
    if release_id:
        record = next((row for row in reversed(state.history) if row.id == release_id), None)
        if record is None:
            raise CommandError(f"Release {release_id} not found")
    elif state.history:
        record = state.history[-1]

    candidates: list[Path] = []
    if record and record.log_path:
        candidates.append(Path(record.log_path))
    if record:
        candidates.append(cfg.state_dir / "logs" / f"{record.id}.log")
        candidates.append(Path("/var/log/velin-deploy") / f"{record.id}.log")
    else:
        log_dir = cfg.state_dir / "logs"
        if log_dir.is_dir():
            newest = sorted(log_dir.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
            candidates.extend(newest[:1])

    for path in candidates:
        if path.is_file():
            return path.read_text()
    raise CommandError("No deploy log found")


def backup_lines(cfg: ProjectConfig) -> list[str]:
    archives = list_backups(cfg)
    if not archives:
        return ["No backups"]
    lines = []
    for archive in archives:
        stamp = datetime.fromtimestamp(archive.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines.append(f"{stamp}\t{format_size(archive.stat().st_size)}\t{archive}")
    return lines


def lock_pid_running(lock_file: Path) -> bool:
    if not lock_file.is_file():
        return False
    for line in lock_file.read_text().splitlines():
        if line.startswith("pid="):
            try:
                os.kill(int(line.split("=", 1)[1]), 0)
                return True
            except (OSError, ValueError):
                return False
    return True
