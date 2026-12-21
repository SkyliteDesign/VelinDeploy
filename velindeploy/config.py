from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class GitPushConfig:
    enabled: bool = False
    remote: str = "skylite-backup"
    branch: str = "main"
    user_name: str = "BirdAPI Server"
    user_email: str = "mail@skylite.design"
    commit_message: str = "Sandbox snapshot {timestamp}"
    only_if_changes: bool = True


@dataclass
class GitConfig:
    remote: str = "origin"
    branch: str = "main"


@dataclass
class BackupConfig:
    enabled: bool = True
    dir: str = "/var/www/backups/velindeploy"
    keep: int = 10
    db_command: str | None = None


@dataclass
class DeployConfig:
    script: str = "scripts/deploy-production.sh"
    timeout_seconds: int = 900


@dataclass
class HealthConfig:
    url: str = ""
    timeout_seconds: int = 30
    retries: int = 3
    interval_seconds: int = 5


@dataclass
class RollbackConfig:
    on_health_failure: bool = True
    restore_files: bool = True
    git_reset: bool = True


@dataclass
class NotifyConfig:
    webhook_url_env: str = "VELINDEPLOY_NOTIFY_URL"
    email_env: str = "VELINDEPLOY_NOTIFY_EMAIL"


@dataclass
class EnvironmentConfig:
    name: str = "production"
    health: HealthConfig | None = None


@dataclass
class ProjectConfig:
    name: str
    path: Path
    git: GitConfig = field(default_factory=GitConfig)
    git_push: GitPushConfig = field(default_factory=GitPushConfig)
    backup: BackupConfig = field(default_factory=BackupConfig)
    deploy: DeployConfig = field(default_factory=DeployConfig)
    health: HealthConfig = field(default_factory=HealthConfig)
    rollback: RollbackConfig = field(default_factory=RollbackConfig)
    notify: NotifyConfig = field(default_factory=NotifyConfig)
    environments: dict[str, EnvironmentConfig] = field(default_factory=dict)
    smoke_command: str | None = None

    @property
    def state_dir(self) -> Path:
        return self.path / ".velin-deploy"

    @property
    def state_file(self) -> Path:
        return self.state_dir / "state.json"

    @property
    def lock_file(self) -> Path:
        return self.state_dir / "deploy.lock"


def _merge_health(base: HealthConfig, override: dict[str, Any] | None) -> HealthConfig:
    if not override:
        return base
    return HealthConfig(
        url=override.get("url", base.url),
        timeout_seconds=int(override.get("timeout_seconds", base.timeout_seconds)),
        retries=int(override.get("retries", base.retries)),
        interval_seconds=int(override.get("interval_seconds", base.interval_seconds)),
    )


def load_config(project_path: Path, environment: str | None = None) -> ProjectConfig:
    config_path = project_path / ".velin-deploy.yml"
    if not config_path.is_file():
        raise FileNotFoundError(f"Missing config: {config_path}")

    raw = yaml.safe_load(config_path.read_text()) or {}
    git_raw = raw.get("git") or {}
    git_push_raw = raw.get("git_push") or {}
    backup_raw = raw.get("backup") or {}
    deploy_raw = raw.get("deploy") or {}
    health_raw = raw.get("health") or {}
    rollback_raw = raw.get("rollback") or {}
    notify_raw = raw.get("notify") or {}

    cfg = ProjectConfig(
        name=str(raw.get("name") or project_path.name),
        path=project_path.resolve(),
        git=GitConfig(
            remote=str(git_raw.get("remote", "origin")),
            branch=str(git_raw.get("branch", "main")),
        ),
        git_push=GitPushConfig(
            enabled=bool(git_push_raw.get("enabled", False)),
            remote=str(git_push_raw.get("remote", "skylite-backup")),
            branch=str(git_push_raw.get("branch", "main")),
            user_name=str(git_push_raw.get("user_name", "BirdAPI Server")),
            user_email=str(git_push_raw.get("user_email", "mail@skylite.design")),
            commit_message=str(git_push_raw.get("commit_message", "Sandbox snapshot {timestamp}")),
            only_if_changes=bool(git_push_raw.get("only_if_changes", True)),
        ),
        backup=BackupConfig(
            enabled=bool(backup_raw.get("enabled", True)),
            dir=str(backup_raw.get("dir", "/var/www/backups/velindeploy")),
            keep=int(backup_raw.get("keep", 10)),
            db_command=backup_raw.get("db_command"),
        ),
        deploy=DeployConfig(
            script=str(deploy_raw.get("script", "scripts/deploy-production.sh")),
            timeout_seconds=int(deploy_raw.get("timeout_seconds", 900)),
        ),
        health=HealthConfig(
            url=str(health_raw.get("url", "")),
            timeout_seconds=int(health_raw.get("timeout_seconds", 30)),
            retries=int(health_raw.get("retries", 3)),
            interval_seconds=int(health_raw.get("interval_seconds", 5)),
        ),
        rollback=RollbackConfig(
            on_health_failure=bool(rollback_raw.get("on_health_failure", True)),
            restore_files=bool(rollback_raw.get("restore_files", True)),
            git_reset=bool(rollback_raw.get("git_reset", True)),
        ),
        notify=NotifyConfig(
            webhook_url_env=str(notify_raw.get("webhook_url_env", "VELINDEPLOY_NOTIFY_URL")),
            email_env=str(notify_raw.get("email_env", "VELINDEPLOY_NOTIFY_EMAIL")),
        ),
        smoke_command=raw.get("smoke_command"),
    )

    for env_name, env_raw in (raw.get("environments") or {}).items():
        if not isinstance(env_raw, dict):
            continue
        cfg.environments[str(env_name)] = EnvironmentConfig(
            name=str(env_name),
            health=_merge_health(cfg.health, env_raw.get("health")),
        )

    if environment and environment in cfg.environments:
        env = cfg.environments[environment]
        if env.health and env.health.url:
            cfg.health = env.health

    return cfg


def find_project_path(explicit: Path | None) -> Path:
    if explicit is not None:
        path = explicit.resolve()
        if not (path / ".velin-deploy.yml").is_file():
            raise FileNotFoundError(f"No .velin-deploy.yml in {path}")
        return path

    cwd = Path.cwd().resolve()
    if (cwd / ".velin-deploy.yml").is_file():
        return cwd

    raise FileNotFoundError("Pass --project or run from a directory with .velin-deploy.yml")
