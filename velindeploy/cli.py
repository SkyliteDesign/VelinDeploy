from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer

from velindeploy.config import find_project_path, load_config
from velindeploy.init_config import write_init_config
from velindeploy.inspect import backup_lines, doctor_checks, incoming_lines, read_release_log, status_lines
from velindeploy.pipeline import Pipeline
from velindeploy.runner import CommandError
from velindeploy.state import StateStore

app = typer.Typer(no_args_is_help=True, help="VelinDeploy — backup, deploy, rollback, health")
releases_app = typer.Typer(help="Release history")
backups_app = typer.Typer(help="Backup archives")
app.add_typer(releases_app, name="releases")
app.add_typer(backups_app, name="backups")


def _pipeline(project: Optional[Path], environment: Optional[str]) -> Pipeline:
    path = find_project_path(project)
    cfg = load_config(path, environment=environment)
    return Pipeline(cfg)


@app.command("run")
def run_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p", help="Project root"),
    environment: Optional[str] = typer.Option(None, "--env", "-e", help="Environment name"),
    skip_backup: bool = typer.Option(False, "--skip-backup"),
    force_lock: bool = typer.Option(False, "--force-lock"),
) -> None:
    """Run full deploy pipeline."""
    try:
        record = _pipeline(project, environment).run(skip_backup=skip_backup, force_lock=force_lock)
        typer.echo(f"Deploy success: {record.id} ({record.sha[:8]})")
    except CommandError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@app.command("pull")
def pull_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p"),
    environment: Optional[str] = typer.Option(None, "--env", "-e"),
) -> None:
    try:
        prev, current = _pipeline(project, environment).pull()
        typer.echo(f"Pulled {prev[:8]} -> {current[:8]}")
    except CommandError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@app.command("push")
def push_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p", help="Project root"),
    environment: Optional[str] = typer.Option(None, "--env", "-e", help="Environment name"),
    force_lock: bool = typer.Option(False, "--force-lock"),
) -> None:
    """Push sandbox snapshot to configured backup remote (git_push in .velin-deploy.yml)."""
    try:
        record = _pipeline(project, environment).push(force_lock=force_lock)
        if record.status == "skipped":
            typer.echo(f"Push skipped: {record.id} (no changes)")
        else:
            typer.echo(f"Push success: {record.id} ({record.sha[:8]})")
    except CommandError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@app.command("backup")
def backup_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p"),
    environment: Optional[str] = typer.Option(None, "--env", "-e"),
) -> None:
    try:
        archive = _pipeline(project, environment).backup()
        typer.echo(str(archive))
    except CommandError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@app.command("health")
def health_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p"),
    environment: Optional[str] = typer.Option(None, "--env", "-e"),
) -> None:
    try:
        _pipeline(project, environment).health()
        typer.echo("Health OK")
    except CommandError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@app.command("rollback")
def rollback_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p"),
    environment: Optional[str] = typer.Option(None, "--env", "-e"),
    confirm: bool = typer.Option(False, "--confirm", help="Required for rollback"),
    release_id: Optional[str] = typer.Option(None, "--release-id"),
) -> None:
    try:
        record = _pipeline(project, environment).rollback(confirm=confirm, release_id=release_id)
        typer.echo(f"Rollback complete: {record.id} -> {record.sha[:8]}")
    except CommandError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@releases_app.command("list")
def releases_list(
    project: Optional[Path] = typer.Option(None, "--project", "-p"),
    environment: Optional[str] = typer.Option(None, "--env", "-e"),
    limit: int = typer.Option(10, "--limit"),
) -> None:
    path = find_project_path(project)
    cfg = load_config(path, environment=environment)
    state = StateStore(cfg.state_file).load()
    for row in reversed(state.history[-limit:]):
        typer.echo(f"{row.id}\t{row.status}\t{row.sha[:8]}\t{row.started_at}")


def _config(project: Optional[Path], environment: Optional[str]):
    path = find_project_path(project)
    return load_config(path, environment=environment)


@app.command("status")
def status_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p"),
    environment: Optional[str] = typer.Option(None, "--env", "-e"),
) -> None:
    """Show branch, commit, last release, lock and backup."""
    try:
        for line in status_lines(_config(project, environment)):
            typer.echo(line)
    except (CommandError, FileNotFoundError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@app.command("doctor")
def doctor_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p"),
    environment: Optional[str] = typer.Option(None, "--env", "-e"),
) -> None:
    """Check git, deploy script, backup path, health URL and write access."""
    try:
        checks = doctor_checks(_config(project, environment))
    except (CommandError, FileNotFoundError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc

    failed = False
    for check in checks:
        mark = "OK" if check.ok else "FAIL"
        typer.echo(f"{mark}\t{check.name}\t{check.detail}")
        if not check.ok:
            failed = True
    if failed:
        raise typer.Exit(code=1)


@app.command("diff")
def diff_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p"),
    environment: Optional[str] = typer.Option(None, "--env", "-e"),
) -> None:
    """Show commits that the next deploy would pull."""
    try:
        for line in incoming_lines(_config(project, environment)):
            typer.echo(line)
    except (CommandError, FileNotFoundError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@app.command("logs")
def logs_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p"),
    environment: Optional[str] = typer.Option(None, "--env", "-e"),
    release_id: Optional[str] = typer.Option(None, "--release-id"),
) -> None:
    """Show the log of the last run or a release id."""
    try:
        typer.echo(read_release_log(_config(project, environment), release_id), nl=False)
    except (CommandError, FileNotFoundError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@backups_app.command("list")
def backups_list_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p"),
    environment: Optional[str] = typer.Option(None, "--env", "-e"),
) -> None:
    """List retained backup archives."""
    try:
        for line in backup_lines(_config(project, environment)):
            typer.echo(line)
    except (CommandError, FileNotFoundError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@app.command("init")
def init_cmd(
    target: Path = typer.Argument(Path.cwd(), help="Project directory"),
    name: Optional[str] = typer.Option(None, "--name"),
) -> None:
    try:
        config_path = write_init_config(target.resolve(), name=name or target.name)
        typer.echo(f"Created {config_path}")
    except FileExistsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc


@app.command("audit-export")
def audit_export_cmd(
    project: Optional[Path] = typer.Option(None, "--project", "-p"),
    output: Path = typer.Option(Path("velin-deploy-audit.csv"), "--output", "-o"),
) -> None:
    from velindeploy.enterprise import export_audit_log

    path = find_project_path(project)
    cfg = load_config(path)
    export_audit_log(cfg.state_file, output)
    typer.echo(str(output.resolve()))


if __name__ == "__main__":
    app()
