from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

app = FastAPI(title="VelinDeploy Webhook", version="0.3.0")

PROJECTS_FILE = Path(os.environ.get("VELINDEPLOY_PROJECTS_FILE", "/etc/velin-deploy/projects.yml"))
CLI_BIN = os.environ.get("VELINDEPLOY_BIN", "velin-deploy")
LOG_DIR = Path(os.environ.get("VELINDEPLOY_WEBHOOK_LOG_DIR", "/var/log/velin-deploy/webhook"))


class WebhookResponse(BaseModel):
    run_id: str
    status: str
    detail: str | None = None


def log_dir() -> Path:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        return LOG_DIR
    except OSError:
        fallback = Path(".velin-deploy/webhook-logs")
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def load_projects() -> dict[str, dict[str, Any]]:
    if not PROJECTS_FILE.is_file():
        return {}
    data = yaml.safe_load(PROJECTS_FILE.read_text()) or {}
    projects = data.get("projects") or {}
    return {str(k): v for k, v in projects.items() if isinstance(v, dict)}


def verify_github_signature(body: bytes, signature: str | None, secret: str) -> bool:
    if not signature or not signature.startswith("sha256="):
        return False
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(f"sha256={digest}", signature)


def verify_gitlab_token(token: str | None, secret: str) -> bool:
    return bool(token) and hmac.compare_digest(token, secret)


def live_approval_required() -> bool:
    return os.environ.get("VELINDEPLOY_REQUIRE_LIVE_APPROVAL", "").strip().lower() in {"1", "true", "yes"}


def live_path_markers() -> tuple[str, ...]:
    raw = os.environ.get("VELINDEPLOY_LIVE_PATHS", "")
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def is_live_path(path: str) -> bool:
    resolved = path.rstrip("/")
    if "/sandbox-" in resolved:
        return False
    return any(resolved == marker or resolved.startswith(marker + "/") for marker in live_path_markers())


def live_approval_present(project_path: str) -> bool:
    """Require a current approval file before a guarded live deploy."""
    env = os.environ.copy()
    active = Path(os.environ.get("VELINDEPLOY_APPROVAL_FILE", ""))
    if active.is_file():
        for line in active.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip().strip('"').strip("'")

    approval_class = env.get("VELIN_APPROVAL_CLASS", "")
    change_id = env.get("VELIN_APPROVAL_CHANGE_ID", "")
    expires = env.get("VELIN_APPROVAL_EXPIRES_AT", "")
    scope = env.get("VELIN_APPROVAL_SCOPE_PATH", "")
    issued_by = env.get("VELIN_APPROVAL_ISSUED_BY", "")
    if not all([approval_class, change_id, expires, scope, issued_by]):
        return False
    if approval_class != "D":
        return False
    try:
        if int(expires) < int(time.time()):
            return False
    except ValueError:
        return False
    if issued_by.lower() in {"agent", "cursor", "auto", "system"}:
        return False
    resolved = str(Path(project_path).resolve())
    if resolved != scope and not resolved.startswith(scope.rstrip("/") + "/"):
        return False
    return True


def queue_run(project: dict[str, Any]) -> str:
    run_id = uuid.uuid4().hex[:12]
    project_path = str(project.get("path", ""))
    env = project.get("environment")
    log_file = log_dir() / f"{run_id}.log"
    cmd = [CLI_BIN, "run", "--project", project_path]
    if env:
        cmd.extend(["--env", str(env)])

    with log_file.open("a") as handle:
        handle.write(f"queued run_id={run_id}\n")
        subprocess.Popen(
            cmd,
            stdout=handle,
            stderr=subprocess.STDOUT,
            cwd=project_path or None,
            env={**os.environ},
        )
    return run_id


def register_pending(project_slug: str, project: dict[str, Any]) -> str:
    """Record webhook intent without executing a guarded live deploy."""
    run_id = uuid.uuid4().hex[:12]
    pending_dir = Path(os.environ.get("VELINDEPLOY_PENDING_DIR", "/var/lib/velin-deploy/pending"))
    pending_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "run_id": run_id,
        "project": project_slug,
        "path": project.get("path"),
        "branch": project.get("branch"),
        "status": "pending_human_approval",
    }
    (pending_dir / f"{run_id}.json").write_text(json.dumps(payload, indent=2) + "\n")
    log_file = log_dir() / f"{run_id}.log"
    log_file.write_text(
        f"BLOCKED live webhook without approval project={project_slug} path={project.get('path')}\n"
    )
    return run_id


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/velin-deploy/webhook/{project_slug}", response_model=WebhookResponse)
async def webhook(
    project_slug: str,
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    x_gitlab_token: str | None = Header(default=None),
) -> WebhookResponse:
    projects = load_projects()
    project = projects.get(project_slug)
    if not project:
        raise HTTPException(status_code=404, detail="Unknown project")

    secret = str(project.get("webhook_secret") or os.environ.get(f"VELINDEPLOY_SECRET_{project_slug.upper()}", ""))
    if not secret:
        raise HTTPException(status_code=500, detail="Webhook secret not configured")

    body = await request.body()
    github_ok = verify_github_signature(body, x_hub_signature_256, secret)
    gitlab_ok = verify_gitlab_token(x_gitlab_token, secret)
    if not github_ok and not gitlab_ok:
        raise HTTPException(status_code=401, detail="Invalid signature")

    payload: dict[str, Any] = {}
    if body:
        try:
            payload = json.loads(body.decode())
        except json.JSONDecodeError:
            payload = {}

    ref = payload.get("ref")
    branch = str(project.get("branch", "main"))
    if ref and not str(ref).endswith(f"/{branch}"):
        return WebhookResponse(run_id="skipped", status="ignored_branch")

    project_path = str(project.get("path", ""))
    env_name = str(project.get("environment") or "")

    if live_approval_required() and (
        is_live_path(project_path) or env_name.lower() in {"live", "production", "prod"}
    ):
        if not live_approval_present(project_path):
            run_id = register_pending(project_slug, project)
            return WebhookResponse(
                run_id=run_id,
                status="blocked_pending_approval",
                detail="Live deploy requires a current approval. The webhook secret alone is not enough.",
            )

    run_id = queue_run(project)
    return WebhookResponse(run_id=run_id, status="accepted")
