# ScholarAI Production Readiness Checklist

Status legend: [x] implemented/verified (static or automated), [ ] not done,
[N/T] NOT TESTED in this environment (external infra unavailable).

## Configuration & secrets
- [x] Environment validation via `scholar.core.config` (fails fast on bad config).
- [x] `.env.example` uses synthetic placeholders; real secrets are not committed.
- [ ] Secret manager integration (recommended; not wired in this environment). [N/T]
- [ ] Production environment variables set and validated. [N/T]

## Containers & orchestration
- [x] `docker-compose.yml` (local) and `infrastructure/docker/docker-compose.prod.yml`
  (prod overrides: no published DB/Redis ports, restart policies, healthchecks,
   resource limits, single scheduler replica).
- [x] Backend Dockerfile exists (per Model 01/README).
- [ ] Container image built and scanned (e.g. Trivy) in a real pipeline. [N/T]
- [ ] TLS/reverse proxy configured in front of the API. [N/T]

## Health, logging, monitoring
- [x] `/healthz` (liveness) and `/readyz` (readiness, DB check) endpoints.
- [x] Structured logging (Model 01).
- [ ] Metrics/tracing integration and alert routing. [N/T]

## Database
- [x] Alembic migrations (head 0012) and offline SQL verified; downgrade tested.
- [x] Constraint/index coverage covered by schema tests (SQLite).
- [ ] PostgreSQL-specific verification (RLS, roles/permissions, JSONB). [N/T]
- [x] Backup/restore documented in the runbook.
- [ ] Automated backup/restore drill performed. [N/T]

## Workers / scheduler
- [x] Celery app with bounded retries, dead-lettering, submit-never-retried,
   queue routing, and a beat entry (`deadline-reminders`).
- [x] Worker/scheduler tests pass.
- [ ] Live worker/beat execution against Redis verified. [N/T]

## CI/CD
- [x] `.github/workflows/ci.yml` (lint, typecheck, import-linter, tests,
   worker/extension tests, compose config + backend image build).
- [ ] Branch protection / required reviewers configured. [N/T] (never bypass)

## Security
- [x] Security model documented; authn/authz/ownership/injection/submission
   invariants tested.
- [ ] Dependency vulnerability scan (pip-audit/npm audit) in CI. [N/T]
- [ ] Container image vulnerability scan. [N/T]

## Frontend / extension
- [ ] Next.js frontend build/deploy (no frontend app exists in the repo). [N/T]
- [x] Chrome extension manifest/security invariants tested.

## Final acceptance
- [ ] Full suite green in CI (currently 214 passed locally on SQLite).
- [ ] Production deployment performed and smoke-tested. [N/T]
- [ ] Restore drill and rollback rehearsed. [N/T]

> This checklist is a static artifact. It must be marked complete only after the
> corresponding runtime steps are actually performed and verified.