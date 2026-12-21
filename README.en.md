# VelinDeploy

Git pull, backup, deploy script, health check, and rollback for any stack.

Deutsche Dokumentation: [README.md](README.md)

## Requirements

- Python 3.10 or newer
- Git
- A project directory with a deploy script

## Install

Linux / macOS / Git Bash:

```bash
git clone https://github.com/SkyliteDesign/VelinDeploy.git
cd VelinDeploy
python3 -m venv .venv
.venv/bin/pip install -e .
```

Windows PowerShell:

```powershell
git clone https://github.com/SkyliteDesign/VelinDeploy.git
cd VelinDeploy
python -m venv .venv
.\.venv\Scripts\pip install -e .
```

ZIP download: [v0.3.0](https://github.com/SkyliteDesign/VelinDeploy/archive/refs/tags/v0.3.0.zip)

## Quick start

```bash
velin-deploy init /var/www/my-app --name my-app
velin-deploy doctor --project /var/www/my-app
velin-deploy diff --project /var/www/my-app
velin-deploy run --project /var/www/my-app
```

Edit `.velin-deploy.yml` first: path, deploy script, and health URL.

## Commands

| Command | Description |
|---------|-------------|
| `init` | Create `.velin-deploy.yml` |
| `doctor` | Check git, deploy script, backup path, health URL, and write access |
| `status` | Show branch, commit, last release, lock, and backup |
| `diff` | Show commits the next deploy would pull |
| `run` | Full pipeline |
| `pull` | Git fetch and fast-forward pull |
| `push` | Snapshot to a backup remote when `git_push` is enabled |
| `backup` | File snapshot |
| `backups list` | List retained archives |
| `health` | HTTP health check |
| `logs` | Show the last run log or `--release-id` |
| `rollback --confirm` | Restore backup and reset git |
| `releases list` | Release history |
| `audit-export` | Export release history as CSV |

## Example configuration

```yaml
name: my-app
path: /var/www/my-app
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
```

## Documentation

- [Quickstart](docs/quickstart.md)
- [Webhook](docs/webhook.md)
- [Enterprise](docs/enterprise.md)
- Product page: [https://birdapi.de/velin-deploy](https://birdapi.de/velin-deploy)

## License

MIT. See [LICENSE](LICENSE).
