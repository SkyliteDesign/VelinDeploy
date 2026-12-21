from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

import httpx


class CommandError(RuntimeError):
    pass


def run_command(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    timeout: int | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    try:
        return subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=merged,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise CommandError(f"Command timed out: {' '.join(cmd)}") from exc


def require_success(result: subprocess.CompletedProcess[str], label: str) -> str:
    output = (result.stdout or "") + (result.stderr or "")
    if result.returncode != 0:
        raise CommandError(f"{label} failed ({result.returncode}):\n{output.strip()}")
    return output.strip()


def _git_command(cmd: list[str], cwd: Path) -> list[str]:
    if not cmd or cmd[0] != "git":
        return cmd

    return ["git", "-c", f"safe.directory={cwd.resolve()}", *cmd[1:]]


def git_current_sha(cwd: Path) -> str:
    result = run_command(_git_command(["git", "rev-parse", "HEAD"], cwd), cwd=cwd)
    return require_success(result, "git rev-parse").splitlines()[-1]


def git_fetch(cwd: Path, remote: str, branch: str) -> None:
    require_success(
        run_command(_git_command(["git", "fetch", remote, branch], cwd), cwd=cwd),
        "git fetch",
    )


def git_incoming_commits(cwd: Path, remote: str, branch: str) -> list[str]:
    git_fetch(cwd, remote, branch)
    remote_ref = f"{remote}/{branch}"
    result = run_command(
        _git_command(["git", "log", "--oneline", f"HEAD..{remote_ref}"], cwd),
        cwd=cwd,
    )
    if result.returncode != 0:
        result = run_command(
            _git_command(["git", "log", "--oneline", "HEAD..FETCH_HEAD"], cwd),
            cwd=cwd,
        )
    output = require_success(result, "git log incoming")
    return [line for line in output.splitlines() if line.strip()]


def git_current_branch(cwd: Path) -> str:
    result = run_command(
        _git_command(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd),
        cwd=cwd,
    )
    return require_success(result, "git branch").splitlines()[-1]


def git_remote_url(cwd: Path, remote: str) -> str:
    result = run_command(
        _git_command(["git", "remote", "get-url", remote], cwd),
        cwd=cwd,
    )
    return require_success(result, "git remote").splitlines()[-1]


def git_ref_exists(cwd: Path, ref: str) -> bool:
    result = run_command(
        _git_command(["git", "rev-parse", "--verify", "--quiet", ref], cwd),
        cwd=cwd,
    )
    return result.returncode == 0


def git_pull(cwd: Path, remote: str, branch: str) -> tuple[str, str]:
    previous = git_current_sha(cwd)
    for cmd, label in [
        (["git", "fetch", remote, branch], "git fetch"),
        (["git", "checkout", branch], "git checkout"),
        (["git", "pull", "--ff-only", remote, branch], "git pull"),
    ]:
        require_success(run_command(_git_command(cmd, cwd), cwd=cwd), label)
    current = git_current_sha(cwd)
    return previous, current


def git_reset_hard(cwd: Path, sha: str) -> None:
    require_success(
        run_command(_git_command(["git", "reset", "--hard", sha], cwd), cwd=cwd),
        "git reset",
    )


def _assert_safe_push_staging(cwd: Path) -> None:
    result = run_command(
        _git_command(["git", "diff", "--cached", "--name-only"], cwd),
        cwd=cwd,
    )
    names = require_success(result, "git diff --cached").splitlines()
    allowed_env_templates = {".env.example", ".env.testing"}
    for name in names:
        base = Path(name).name
        if base == ".env":
            raise CommandError(f"Refusing to push secret file: {name}")
        if base.startswith(".env.") and base not in allowed_env_templates:
            raise CommandError(f"Refusing to push secret file: {name}")


def git_push_snapshot(
    cwd: Path,
    *,
    remote: str,
    branch: str,
    user_name: str,
    user_email: str,
    commit_message: str,
    only_if_changes: bool,
) -> tuple[str | None, str]:
    """Stage, commit (optional), and push to backup remote. Returns (sha or None, log summary)."""
    logs: list[str] = []

    status = run_command(_git_command(["git", "status", "--porcelain"], cwd), cwd=cwd)
    dirty = require_success(status, "git status").strip()
    if not dirty:
        if only_if_changes:
            logs.append("no changes to push")
            return None, "\n".join(logs)
        logs.append("working tree clean; creating empty commit marker skipped")

    for key, value in (
        ("user.name", user_name),
        ("user.email", user_email),
    ):
        require_success(
            run_command(_git_command(["git", "config", key, value], cwd), cwd=cwd),
            f"git config {key}",
        )

    require_success(
        run_command(_git_command(["git", "add", "-A"], cwd), cwd=cwd),
        "git add",
    )

    if only_if_changes:
        diff = run_command(_git_command(["git", "diff", "--cached", "--quiet"], cwd), cwd=cwd)
        if diff.returncode == 0:
            logs.append("no staged changes after add")
            return None, "\n".join(logs)

    _assert_safe_push_staging(cwd)

    msg = commit_message
    require_success(
        run_command(_git_command(["git", "commit", "-m", msg], cwd), cwd=cwd),
        "git commit",
    )
    sha = git_current_sha(cwd)
    logs.append(f"committed {sha[:8]}")

    push_cmds = [
        (["git", "push", remote, f"HEAD:{branch}"], "git push"),
    ]
    pushed = False
    last_error = ""
    for cmd, label in push_cmds:
        result = run_command(_git_command(cmd, cwd), cwd=cwd)
        if result.returncode == 0:
            pushed = True
            logs.append(f"pushed to {remote}/{branch}")
            break
        last_error = (result.stdout or "") + (result.stderr or "")
        if "failed to push some refs" in last_error.lower() or "rejected" in last_error.lower():
            require_success(
                run_command(
                    _git_command(["git", "push", "-u", remote, f"HEAD:{branch}", "--force"], cwd),
                    cwd=cwd,
                ),
                "git push --force (initial backup repo)",
            )
            logs.append(f"force-pushed to {remote}/{branch}")
            pushed = True
            break
    if not pushed:
        raise CommandError(f"git push failed:\n{last_error.strip()}")

    return sha, "\n".join(logs)


def health_check(url: str, *, timeout: int, retries: int, interval: int) -> None:
    if not url:
        raise CommandError("Health URL is not configured")

    last_error = "unknown"
    for attempt in range(1, retries + 1):
        try:
            response = httpx.get(url, timeout=timeout, follow_redirects=True)
            if 200 <= response.status_code < 300:
                return
            last_error = f"HTTP {response.status_code}"
        except httpx.HTTPError as exc:
            last_error = str(exc)
        if attempt < retries:
            time.sleep(interval)

    raise CommandError(f"Health check failed after {retries} attempts: {last_error}")
