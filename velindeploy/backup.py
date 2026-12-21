from __future__ import annotations

import os
import shutil
import subprocess
import tarfile
from datetime import datetime, timezone
from pathlib import Path

from velindeploy.config import ProjectConfig
from velindeploy.runner import CommandError, require_success, run_command


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def _prune_backups(backup_dir: Path, keep: int) -> None:
    archives = sorted(backup_dir.glob("*.tar.gz"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in archives[keep:]:
        old.unlink(missing_ok=True)


def backup_dir_for(cfg: ProjectConfig) -> Path:
    return Path(cfg.backup.dir) / cfg.name.replace("/", "_")


def list_backups(cfg: ProjectConfig) -> list[Path]:
    backup_dir = backup_dir_for(cfg)
    if not backup_dir.is_dir():
        return []
    return sorted(backup_dir.glob("*.tar.gz"), key=lambda p: p.stat().st_mtime, reverse=True)


def create_backup(cfg: ProjectConfig) -> Path:
    if not cfg.backup.enabled:
        raise CommandError("Backup is disabled in config")

    backup_dir = backup_dir_for(cfg)
    backup_dir.mkdir(parents=True, exist_ok=True)
    archive = backup_dir / f"{_timestamp()}.tar.gz"

    excludes = [
        "--exclude=.git",
        "--exclude=node_modules",
        "--exclude=vendor",
        "--exclude=.velin-deploy",
    ]
    cmd = ["tar", "-czf", str(archive), *excludes, "-C", str(cfg.path.parent), cfg.path.name]
    require_success(run_command(cmd), "file backup")

    if cfg.backup.db_command:
        db_file = backup_dir / f"{archive.stem}-db.sql"
        result = run_command(["bash", "-lc", cfg.backup.db_command], cwd=cfg.path)
        if result.returncode != 0:
            raise CommandError(f"DB backup failed:\n{(result.stdout or '') + (result.stderr or '')}")
        db_file.write_text(result.stdout or "")

    _prune_backups(backup_dir, cfg.backup.keep)
    return archive


def restore_backup(cfg: ProjectConfig, archive: Path) -> None:
    if not archive.is_file():
        raise CommandError(f"Backup not found: {archive}")

    staging = cfg.path.parent / f".velin-restore-{archive.stem}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    require_success(run_command(["tar", "-xzf", str(archive), "-C", str(staging)]), "restore extract")

    extracted = staging / cfg.path.name
    if not extracted.is_dir():
        raise CommandError(f"Unexpected backup layout in {archive}")

    for child in cfg.path.iterdir():
        if child.name in {".git", ".velin-deploy"}:
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()

    for child in extracted.iterdir():
        if child.name == ".git":
            continue
        dest = cfg.path / child.name
        if child.is_dir():
            shutil.copytree(child, dest)
        else:
            shutil.copy2(child, dest)

    shutil.rmtree(staging, ignore_errors=True)
