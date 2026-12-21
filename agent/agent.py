#!/usr/bin/env python3
"""VelinDeploy remote agent — heartbeat, pending commands, local velin-deploy run."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx

INSTALL_ID = os.environ.get("VELINDEPLOY_INSTALL_ID", uuid.uuid4().hex)
PORTAL_URL = os.environ.get("VELINDEPLOY_PORTAL_URL", "").rstrip("/")
LICENSE_KEY = os.environ.get("VELINDEPLOY_LICENSE_KEY", "")
CLI_BIN = os.environ.get("VELINDEPLOY_BIN", "velin-deploy")
PROJECTS_FILE = Path(os.environ.get("VELINDEPLOY_PROJECTS_MAP", "/etc/velin-deploy/agent-projects.json"))
POLL_SECONDS = int(os.environ.get("VELINDEPLOY_POLL_SECONDS", "30"))


def load_projects() -> dict[str, str]:
    if not PROJECTS_FILE.is_file():
        return {}
    return json.loads(PROJECTS_FILE.read_text())


def run_local(project_id: int, environment: str | None) -> tuple[str, str]:
    projects = load_projects()
    path = projects.get(str(project_id))
    if not path:
        return "failed", f"Unknown project_id {project_id}"

    cmd = [CLI_BIN, "run", "--project", path]
    if environment:
        cmd.extend(["--env", environment])
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=960)
    output = (result.stdout or "") + (result.stderr or "")
    return ("success" if result.returncode == 0 else "failed", output)


def heartbeat(client: httpx.Client) -> list[dict]:
    response = client.post(
        f"{PORTAL_URL}/api/velindeploy/v1/heartbeat",
        json={
            "install_id": INSTALL_ID,
            "hostname": os.uname().nodename,
            "agent_version": "0.1.0",
        },
        headers={
            "Authorization": f"Bearer {LICENSE_KEY}",
            "X-Install-Id": INSTALL_ID,
        },
        timeout=30,
    )
    response.raise_for_status()
    return response.json().get("commands", [])


def report(client: httpx.Client, run_id: int, status: str, output: str) -> None:
    client.post(
        f"{PORTAL_URL}/api/velindeploy/v1/results",
        json={"run_id": run_id, "status": status, "output": output[:50000]},
        headers={"Authorization": f"Bearer {LICENSE_KEY}"},
        timeout=30,
    )


def main() -> int:
    if not LICENSE_KEY or not PORTAL_URL:
        print("VELINDEPLOY_LICENSE_KEY and VELINDEPLOY_PORTAL_URL required", file=sys.stderr)
        return 1

    with httpx.Client() as client:
        while True:
            try:
                commands = heartbeat(client)
                for cmd in commands:
                    run_id = int(cmd["id"])
                    params = cmd.get("params") or {}
                    status, output = run_local(
                        int(params.get("project_id", 0)),
                        params.get("environment"),
                    )
                    report(client, run_id, status, output)
            except Exception as exc:
                print(f"agent error: {exc}", file=sys.stderr)
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    raise SystemExit(main())
