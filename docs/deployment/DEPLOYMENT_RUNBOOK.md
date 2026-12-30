# ScholarAI Deployment Runbook

> Runtime status: Docker/Postgres/Redis are not installed or reachable in the
> authoring environment, so **no deployment was executed or runtime-verified**
> here. This runbook documents the intended production deployment; treat it as
> NOT VERIFIED until performed in a real environment.

## Prerequisites
- Docker Engine + Compose v2, a reachable PostgreSQL 16, Redis 7 (AOF, noeviction),
  and a TLS-terminating reverse proxy for the API.
- Secrets provisioned out-of-band (secret manager or injected env). Never commit
  real secrets; `.env` is gitignored and holds placeholders only.

## Configuration
1. Copy `.env.example` to the production env store (not the repo).
2. Set required values: `SCHOLAR_ENV=production`, `DATABASE_URL`,
   `DATABASE_APP_ROLE_URL`, `REDIS_URL`, `SESSION_PEPPER`, `CSRF_SECRET`,
   and any object-storage/email settings if used. For a live LLM, set
   `LLM_PROVIDER=openai_compatible`, `LLM_MODEL`, `LLM_BASE_URL`, and inject
   `LLM_API_KEY` from the secret store; the default `deterministic` provider is
   offline. Web builds require `NEXT_PUBLIC_API_BASE_URL`.
3. Validate configuration starts the app and fails fast on missing required
   vars (see `scholar.core.config`).

## Migrate
```
docker compose -f docker-compose.yml -f infrastructure/docker/docker-compose.prod.yml run --rm backend \
  python -m scholar.cli upgrade-db
```
(Equivalent: `alembic upgrade head` with the app role that owns migrations.)

## Start roles
```
# API (behind proxy/TLS)
docker compose ... up -d backend
# Background worker
docker compose ... up -d worker
# Single scheduler/beat replica (must be one)
docker compose ... up -d scheduler
```

## Health and readiness
- Liveness: `GET /healthz` -> 200.
- Readiness: `GET /readyz` (checks PostgreSQL and Redis connectivity via `check_readiness`).
- Container healthchecks are defined in the prod compose override.

## Verification after deploy
1. `GET /healthz` and `GET /readyz` return 200.
2. Run a smoke registration/login in an isolated account (no real users).
3. Confirm the worker processes a task and the scheduler triggers the beat jobs
   (`deadline-reminders` and `discovery-refresh`) without errors.
4. Check structured logs for errors and confirm no secrets are logged.

## Backup / restore
- Back up PostgreSQL (physical/logical) and Redis AOF per your policy; document
  RPO/RTO. Restore into a fresh instance, re-run migrations if needed, and
  verify `/readyz`.

## Rollback
- Revert the image tag, re-run the previous migration revision if the schema
  changed incompatibly (test downgrades first), and restart roles. Never
  force-push or rewrite history to "fix" production.

## Secrets management
- Prefer a secret manager; inject at runtime. Rotate `SESSION_PEPPER`/`CSRF_SECRET`
  per policy (note: rotating invalidates sessions). Do not commit secrets.