# VelinDeploy Enterprise

## Staging / Production

Use `environments` in `.velin-deploy.yml`:

```yaml
environments:
  staging:
    health:
      url: https://staging.example.com/up
  production:
    health:
      url: https://example.com/up
```

Run with `--env staging` or `--env production`.

## Migration gate

For Laravel apps, the pipeline runs `php artisan migrate --pretend` before deploy.

## Smoke tests

Set `smoke_command` in `.velin-deploy.yml`.

## Checks before deploy

```bash
velin-deploy doctor --project /var/www/my-app
velin-deploy diff --project /var/www/my-app
velin-deploy status --project /var/www/my-app
```

## Audit export

```bash
velin-deploy audit-export --project /var/www/my-app -o audit.csv
```

## Logs and backups

```bash
velin-deploy logs --project /var/www/my-app
velin-deploy backups list --project /var/www/my-app
```
