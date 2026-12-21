# VelinDeploy Webhook Receiver

Small FastAPI service that validates GitHub or GitLab webhooks and queues `velin-deploy run`.

## Install

```bash
git clone https://github.com/SkyliteDesign/VelinDeploy.git
cd VelinDeploy
python3 -m venv .venv
.venv/bin/pip install -e .
```

## Configuration

Create `/etc/velin-deploy/projects.yml` from `deploy/projects.example.yml`:

```yaml
projects:
  my-app:
    path: /var/www/my-app
    branch: main
    webhook_secret: "change-me"
```

Environment:

- `VELINDEPLOY_PROJECTS_FILE` — path to the projects YAML
- `VELINDEPLOY_BIN` — path to the CLI, default `velin-deploy`
- `VELINDEPLOY_WEBHOOK_LOG_DIR` — webhook log directory

## Run

```bash
uvicorn velindeploy.webhook.app:app --host 127.0.0.1 --port 8787
```

## Endpoint

`POST /velin-deploy/webhook/{project_slug}`

- GitHub: `X-Hub-Signature-256`
- GitLab: `X-Gitlab-Token`

A matching branch starts `velin-deploy run`. Another branch returns `ignored_branch`.

Response example: `{"run_id":"...","status":"accepted"}`
