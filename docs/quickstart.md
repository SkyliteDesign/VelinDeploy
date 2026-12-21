# VelinDeploy Quickstart

## 1. Install

```bash
git clone https://github.com/SkyliteDesign/VelinDeploy.git
cd VelinDeploy
python3 -m venv .venv
.venv/bin/pip install -e .
```

## 2. Initialize the project

```bash
velin-deploy init /var/www/my-app --name my-app
```

Edit `.velin-deploy.yml`: set `path`, `deploy.script`, and `health.url`.

## 3. Check and preview

```bash
velin-deploy doctor --project /var/www/my-app
velin-deploy status --project /var/www/my-app
velin-deploy diff --project /var/www/my-app
```

## 4. Run the pipeline

```bash
velin-deploy run --project /var/www/my-app
velin-deploy logs --project /var/www/my-app
velin-deploy backups list --project /var/www/my-app
```

Rollback only with confirmation:

```bash
velin-deploy rollback --project /var/www/my-app --confirm
```

## 5. Webhook

See [webhook.md](webhook.md) and `templates/github-action-webhook.yml`.

## Git and data

VelinDeploy pulls source code onto the server. Secrets, uploads, and databases stay on the server and do not belong in the repository.
