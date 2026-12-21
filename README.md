# VelinDeploy

Git Pull, Backup, Deploy-Skript, Health Check und Rollback für beliebige Stacks.

English documentation: [README.en.md](README.en.md)

## Voraussetzungen

- Python 3.10 oder neuer
- Git
- Ein Projektverzeichnis mit Deploy-Skript

## Installation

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

ZIP-Download: [v0.3.0](https://github.com/SkyliteDesign/VelinDeploy/archive/refs/tags/v0.3.0.zip)

## Schnellstart

```bash
velin-deploy init /var/www/my-app --name my-app
velin-deploy doctor --project /var/www/my-app
velin-deploy diff --project /var/www/my-app
velin-deploy run --project /var/www/my-app
```

Passe vorher `.velin-deploy.yml` an: Pfad, Deploy-Skript und Health-URL.

## Befehle

| Befehl | Beschreibung |
|--------|--------------|
| `init` | `.velin-deploy.yml` anlegen |
| `doctor` | Git, Skript, Backup-Pfad, Health-URL und Schreibrechte prüfen |
| `status` | Branch, Commit, letztes Release, Lock und Backup anzeigen |
| `diff` | Commits zeigen, die der nächste Deploy holen würde |
| `run` | Volle Pipeline |
| `pull` | Git Fetch und Fast-Forward-Pull |
| `push` | Snapshot auf ein Backup-Remote, wenn `git_push` aktiv ist |
| `backup` | Datei-Snapshot |
| `backups list` | Behaltene Archive auflisten |
| `health` | HTTP Health Check |
| `logs` | Log des letzten Laufs oder `--release-id` |
| `rollback --confirm` | Backup wiederherstellen und Git zurücksetzen |
| `releases list` | Release-Historie |
| `audit-export` | Release-Historie als CSV |

## Beispielkonfiguration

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

## Dokumentation

- [Quickstart](docs/quickstart.md)
- [Webhook](docs/webhook.md)
- [Enterprise](docs/enterprise.md)
- Produktseite: [https://birdapi.de/velin-deploy](https://birdapi.de/velin-deploy)

## Lizenz

MIT. Siehe [LICENSE](LICENSE).
