from __future__ import annotations

import os

import httpx

from velindeploy.config import ProjectConfig


def notify_ecosystem(cfg: ProjectConfig, *, event: str, sha: str | None = None) -> None:
    """Optional hooks to Velin Puls and VelinSentinel after deploy events."""
    puls_url = os.environ.get("VELINDEPLOY_PULS_HOOK_URL", "").strip()
    if puls_url and event == "success" and cfg.health.url:
        try:
            httpx.post(
                puls_url,
                json={
                    "domain": cfg.health.url,
                    "source": "velin-deploy",
                    "project": cfg.name,
                    "sha": sha,
                },
                timeout=10,
            )
        except httpx.HTTPError:
            pass

    sentinel_url = os.environ.get("VELINDEPLOY_SENTINEL_AUDIT_URL", "").strip()
    if sentinel_url:
        try:
            httpx.post(
                sentinel_url,
                json={"event": f"deploy.{event}", "project": cfg.name, "sha": sha},
                timeout=10,
            )
        except httpx.HTTPError:
            pass
