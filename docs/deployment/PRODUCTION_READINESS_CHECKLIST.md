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
- [ ] Scheduled/background scholarship ingestion implemented and run (Model 11
  has API/worker ingest endpoint only).

## CI/CD
- [x] `.github/workflows/ci.yml` (SHA-256-safe `actions/checkout@v7`; ruff,
  mypy, `lint-imports`; full pytest; worker/extension tests; frontend
  typecheck/lint/Vitest/build; compose config + backend image build).
- [x] CI green on final documented code state (`dfb66a0`): push run
  `52257692977` and PR #45 run `52257700677`; earlier runs `52257212574` /
  `52257219025` covered `7581e95`.
- [ ] Branch protection / required reviewers configured. [N/T] (never bypass)

## Security
- [x] Security model documented; authn/authz/ownership/injection/submission
   invariants tested.
- [ ] Dependency vulnerability scan (pip-audit/npm audit) in CI. [N/T]
- [ ] Container image vulnerability scan. [N/T]

## AI / external integrations
- [ ] Real LLM provider connection verified (Model 15 currently implements only
  the deterministic provider behind the provider abstraction). [N/T]
- [ ] External scholarship-source integrations verified. [N/T]

## Frontend / extension
- [x] Next.js frontend typecheck, lint, Vitest (27 tests) and production build
  verified locally and in CI (20 static routes).
- [ ] Next.js production deployment smoke-tested. [N/T]
- [x] Chrome extension manifest/security invariants tested.

## Final acceptance
- [x] PR #44 and PR #45 merged/closed (2026-12-28); `develop` and `main` share
  the integrated content (last audited SHAs: `dfb66a0` / `8b6ab95`).
- [x] Full suite green in CI (runs `52257692977` / `52257700677` on commit
  `dfb66a0`; 221 local SQLite tests plus frontend checks).
- [ ] Production deployment performed and smoke-tested. [N/T]
- [ ] Restore drill and rollback rehearsed. [N/T]

> This checklist is a static artifact. It must be marked complete only after the
> corresponding runtime steps are actually performed and verified.