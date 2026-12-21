from __future__ import annotations

import json
from pathlib import Path

from velindeploy.config import ProjectConfig
from velindeploy.runner import CommandError, require_success, run_command


def migration_dry_run(cfg: ProjectConfig) -> str | None:
    """Optional DB migration gate (Laravel artisan migrate --pretend)."""
    artisan = cfg.path / "artisan"
    if not artisan.is_file():
        return None
    result = run_command(
        ["php", "artisan", "migrate", "--pretend", "--force"],
        cwd=cfg.path,
        timeout=120,
    )
    return require_success(result, "migrate dry-run")


def export_audit_log(state_file: Path, output: Path) -> None:
    data = json.loads(state_file.read_text()) if state_file.is_file() else {}
    rows = data.get("history", [])
    lines = ["run_id,sha,status,started_at,finished_at,message"]
    for row in rows:
        lines.append(",".join([
            str(row.get("id", "")),
            str(row.get("sha", "")),
            str(row.get("status", "")),
            str(row.get("started_at", "")),
            str(row.get("finished_at", "")),
            json.dumps(row.get("message") or ""),
        ]))
    output.write_text("\n".join(lines) + "\n")
