from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from velindeploy.backup import create_backup, restore_backup
from velindeploy.config import ProjectConfig
from velindeploy.enterprise import migration_dry_run
from velindeploy.integrations import notify_ecosystem
from velindeploy.lock import deploy_lock
from velindeploy.notify import send_notification
from velindeploy.runner import (
    CommandError,
    git_current_sha,
    git_pull,
    git_push_snapshot,
    git_reset_hard,
    health_check,
    require_success,
    run_command,
)
from velindeploy.state import DeployState, ReleaseRecord, StateStore, utc_now_iso


def _write_system_log(run_id: str, text: str) -> None:
    try:
        path = Path("/var/log/velin-deploy")
        path.mkdir(parents=True, exist_ok=True)
        (path / f"{run_id}.log").write_text(text)
    except OSError:
        return


class Pipeline:
    def __init__(self, cfg: ProjectConfig):
        self.cfg = cfg
        self.store = StateStore(cfg.state_file)

    def _write_log(self, run_id: str, lines: list[str]) -> Path:
        text = "\n".join(lines) + "\n"
        log_dir = self.cfg.state_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"{run_id}.log"
        log_path.write_text(text)
        _write_system_log(run_id, text)
        return log_path

    def pull(self) -> tuple[str, str]:
        return git_pull(self.cfg.path, self.cfg.git.remote, self.cfg.git.branch)

    def backup(self) -> Path:
        return create_backup(self.cfg)

    def deploy_script(self) -> str:
        script = self.cfg.path / self.cfg.deploy.script
        if not script.is_file():
            raise CommandError(f"Deploy script missing: {script}")
        result = run_command(
            ["bash", str(script)],
            cwd=self.cfg.path,
            timeout=self.cfg.deploy.timeout_seconds,
        )
        return require_success(result, "deploy script")

    def health(self) -> None:
        health_check(
            self.cfg.health.url,
            timeout=self.cfg.health.timeout_seconds,
            retries=self.cfg.health.retries,
            interval=self.cfg.health.interval_seconds,
        )

    def smoke(self) -> str | None:
        if not self.cfg.smoke_command:
            return None
        result = run_command(
            ["bash", "-lc", self.cfg.smoke_command],
            cwd=self.cfg.path,
            timeout=120,
        )
        return require_success(result, "smoke test")

    def rollback(self, *, confirm: bool = True, release_id: str | None = None) -> ReleaseRecord:
        if not confirm:
            raise CommandError("Rollback requires --confirm")

        state = self.store.load()
        target_backup = state.current_backup
        target_sha = state.previous_sha

        if release_id:
            match = next((h for h in reversed(state.history) if h.id == release_id), None)
            if not match or not match.backup_path:
                raise CommandError(f"Release {release_id} has no backup")
            target_backup = match.backup_path
            target_sha = match.sha

        if not target_backup or not target_sha:
            raise CommandError("No rollback target in state")

        logs: list[str] = []
        run_id = str(uuid.uuid4())
        logs.append(f"rollback start {utc_now_iso()}")

        if self.cfg.rollback.restore_files:
            restore_backup(self.cfg, Path(target_backup))
            logs.append(f"restored files from {target_backup}")

        if self.cfg.rollback.git_reset:
            git_reset_hard(self.cfg.path, target_sha)
            logs.append(f"git reset --hard {target_sha}")

        if self.cfg.health.url:
            self.health()
            logs.append("health ok after rollback")

        record = ReleaseRecord(
            id=run_id,
            sha=target_sha,
            status="rolled_back",
            started_at=utc_now_iso(),
            finished_at=utc_now_iso(),
            backup_path=target_backup,
            log_path=str(self._write_log(run_id, logs)),
            message="manual rollback",
        )
        state.history.append(record)
        state.current_release = run_id
        self.store.save(state)
        send_notification(
            self.cfg.notify,
            subject=f"[VelinDeploy] Rollback {self.cfg.name}",
            body=f"Project {self.cfg.name} rolled back to {target_sha}",
        )
        return record

    def run(self, *, skip_backup: bool = False, force_lock: bool = False) -> ReleaseRecord:
        run_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:8]
        logs: list[str] = [f"run {run_id} start {utc_now_iso()}"]
        state = self.store.load()
        previous_sha = git_current_sha(self.cfg.path)

        with deploy_lock(self.cfg.lock_file, force=force_lock):
            backup_path: str | None = None
            try:
                if not skip_backup:
                    archive = self.backup()
                    backup_path = str(archive)
                    logs.append(f"backup {backup_path}")

                prev, current = self.pull()
                logs.append(f"git {prev[:8]} -> {current[:8]}")
                if prev == current:
                    logs.append("no new commits")

                migrate_out = migration_dry_run(self.cfg)
                if migrate_out:
                    logs.append(f"migrate dry-run ok")

                deploy_out = self.deploy_script()
                if deploy_out:
                    logs.append(deploy_out)

                smoke_out = self.smoke()
                if smoke_out:
                    logs.append(f"smoke: {smoke_out}")

                self.health()
                logs.append("health ok")

                record = ReleaseRecord(
                    id=run_id,
                    sha=current,
                    status="success",
                    started_at=logs[0].split()[-1],
                    finished_at=utc_now_iso(),
                    backup_path=backup_path,
                    log_path=str(self._write_log(run_id, logs)),
                )
                state.previous_release = state.current_release
                state.previous_sha = previous_sha
                state.current_release = run_id
                state.current_backup = backup_path
                state.history.append(record)
                self.store.save(state)
                send_notification(
                    self.cfg.notify,
                    subject=f"[VelinDeploy] Success {self.cfg.name}",
                    body=f"Deploy succeeded for {self.cfg.name} ({current[:8]})",
                )
                notify_ecosystem(self.cfg, event="success", sha=current)
                return record

            except Exception as exc:
                logs.append(f"ERROR: {exc}")
                self._write_log(run_id, logs)

                if self.cfg.rollback.on_health_failure and backup_path and previous_sha:
                    try:
                        if self.cfg.rollback.restore_files:
                            restore_backup(self.cfg, Path(backup_path))
                        if self.cfg.rollback.git_reset:
                            git_reset_hard(self.cfg.path, previous_sha)
                        if self.cfg.health.url:
                            self.health()
                        status = "rolled_back"
                        logs.append("automatic rollback succeeded")
                    except Exception as rb_exc:
                        status = "failed"
                        logs.append(f"rollback failed: {rb_exc}")
                else:
                    status = "failed"

                self._write_log(run_id, logs)
                record = ReleaseRecord(
                    id=run_id,
                    sha=previous_sha,
                    status=status,
                    started_at=utc_now_iso(),
                    finished_at=utc_now_iso(),
                    backup_path=backup_path,
                    log_path=str(self.cfg.state_dir / "logs" / f"{run_id}.log"),
                    message=str(exc),
                )
                state.history.append(record)
                self.store.save(state)
                send_notification(
                    self.cfg.notify,
                    subject=f"[VelinDeploy] Failed {self.cfg.name}",
                    body=f"Deploy failed for {self.cfg.name}: {exc}",
                )
                raise CommandError(str(exc)) from exc

    def push(self, *, force_lock: bool = False) -> ReleaseRecord:
        push_cfg = self.cfg.git_push
        if not push_cfg.enabled:
            raise CommandError("git_push is disabled in .velin-deploy.yml")

        run_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + "-push-" + uuid.uuid4().hex[:8]
        logs: list[str] = [f"push {run_id} start {utc_now_iso()}"]
        state = self.store.load()
        previous_sha = git_current_sha(self.cfg.path)

        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        commit_message = push_cfg.commit_message.replace("{timestamp}", timestamp)

        with deploy_lock(self.cfg.lock_file, force=force_lock):
            try:
                sha, push_log = git_push_snapshot(
                    self.cfg.path,
                    remote=push_cfg.remote,
                    branch=push_cfg.branch,
                    user_name=push_cfg.user_name,
                    user_email=push_cfg.user_email,
                    commit_message=commit_message,
                    only_if_changes=push_cfg.only_if_changes,
                )
                logs.append(push_log)
                status = "success" if sha else "skipped"
                record_sha = sha or previous_sha
                if not sha:
                    logs.append("push skipped (no changes)")

                record = ReleaseRecord(
                    id=run_id,
                    sha=record_sha,
                    status=status,
                    started_at=logs[0].split()[-1],
                    finished_at=utc_now_iso(),
                    log_path=str(self._write_log(run_id, logs)),
                    message="git push snapshot",
                )
                state.history.append(record)
                self.store.save(state)
                if sha:
                    send_notification(
                        self.cfg.notify,
                        subject=f"[VelinDeploy] Push {self.cfg.name}",
                        body=f"Pushed {self.cfg.name} to {push_cfg.remote}/{push_cfg.branch} ({sha[:8]})",
                    )
                return record
            except Exception as exc:
                logs.append(f"ERROR: {exc}")
                self._write_log(run_id, logs)
                record = ReleaseRecord(
                    id=run_id,
                    sha=previous_sha,
                    status="failed",
                    started_at=utc_now_iso(),
                    finished_at=utc_now_iso(),
                    log_path=str(self.cfg.state_dir / "logs" / f"{run_id}.log"),
                    message=str(exc),
                )
                state.history.append(record)
                self.store.save(state)
                send_notification(
                    self.cfg.notify,
                    subject=f"[VelinDeploy] Push failed {self.cfg.name}",
                    body=f"Git push failed for {self.cfg.name}: {exc}",
                )
                raise CommandError(str(exc)) from exc
