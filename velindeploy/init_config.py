from __future__ import annotations

from pathlib import Path

DEFAULT_CONFIG = """name: my-project
path: /var/www/my-project
git:
  remote: origin
  branch: main
backup:
  enabled: true
  dir: /var/www/backups/velindeploy
  keep: 10
deploy:
  script: scripts/deploy-production.sh
  timeout_seconds: 900
health:
  url: https://example.com/up
  retries: 3
rollback:
  on_health_failure: true
  restore_files: true
  git_reset: true
notify:
  webhook_url_env: VELINDEPLOY_NOTIFY_URL
  email_env: VELINDEPLOY_NOTIFY_EMAIL
"""


def write_init_config(target: Path, *, name: str | None = None) -> Path:
    config_path = target / ".velin-deploy.yml"
    if config_path.exists():
        raise FileExistsError(str(config_path))

    content = DEFAULT_CONFIG
    if name:
        content = content.replace("name: my-project", f"name: {name}", 1)
        content = content.replace("path: /var/www/my-project", f"path: {target}", 1)

    config_path.write_text(content)
    (target / ".velin-deploy").mkdir(exist_ok=True)
    return config_path
