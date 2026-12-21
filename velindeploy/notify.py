from __future__ import annotations

import os
import smtplib
import subprocess
from email.message import EmailMessage

import httpx

from velindeploy.config import NotifyConfig


def send_notification(cfg: NotifyConfig, *, subject: str, body: str) -> None:
    webhook = os.environ.get(cfg.webhook_url_env, "").strip()
    if webhook:
        try:
            httpx.post(webhook, json={"subject": subject, "body": body}, timeout=15)
        except httpx.HTTPError:
            pass

    email = os.environ.get(cfg.email_env, "").strip()
    if email:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = os.environ.get("VELINDEPLOY_MAIL_FROM", "velin-deploy@localhost")
        msg["To"] = email
        msg.set_content(body)
        try:
            subprocess.run(
                ["sendmail", "-t"],
                input=msg.as_string(),
                text=True,
                capture_output=True,
                check=False,
            )
        except OSError:
            pass
