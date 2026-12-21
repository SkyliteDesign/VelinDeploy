# Changelog

All notable changes to VelinDeploy will be documented in this file.

## Unreleased

## [0.3.0] - 2026-12-21

### Added
- **CLI:** `status`, `doctor`, `diff`, `logs` und `backups list`.
- **Logs:** Deploy-Logs liegen zusätzlich unter `.velin-deploy/logs/`.

### Fixed
- **Rollback:** `rollback --confirm` führt den Rollback aus. Ohne `--confirm` bricht der Befehl ab.

### Changed
- Installation und Download über das öffentliche GitHub-Repository.

## [0.2.0] - 2026-06-11

### Added
- **Enterprise:** Staging/Production-Umgebungen, Migration-Dry-Run (Laravel), Audit-Log-Export.
- **Integrationen:** Optionale Hooks zu VelinPuls und VelinSentinel nach Deploy-Events.
- **Deploy-Lock:** Parallele Pipeline-Läufe werden serialisiert.

### Changed
- Erweiterte Pipeline mit Smoke-Tests und `environments`-Konfiguration in `.velin-deploy.yml`.

## [0.1.0] - 2026-06-07

### Added
- **CLI:** `velin-deploy` mit Git Pull, Backup, Deploy, Rollback und Health Check.
- **Webhook:** FastAPI-Webhook für CI/CD-Trigger.
- **Templates:** Laravel, Next.js und Static-Site Deploy-Konfigurationen.
- **Agent:** Remote Deploy-Agent mit systemd-Service.
