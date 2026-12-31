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
- [x] `/healthz` (liveness) and `/readyz` (readiness; checks PostgreSQL and Redis) endpoints.
- [x] Structured logging (Model 01).
- [ ] Metrics/tracing integration and alert routing. [N/T]

## Database
- [x] Alembic migrations (head 0015, 44 tables) and offline SQL verified; downgrade tested.
- [x] Constraint/index coverage covered by schema tests (SQLite).
- [ ] PostgreSQL-specific verification (RLS, roles/permissions, JSONB). [N/T]
- [x] Backup/restore documented in the runbook.
- [ ] Automated backup/restore drill performed. [N/T]

## Workers / scheduler
- [x] Celery app with bounded retries, dead-lettering, submit-never-retried,
   queue routing, and beat entries (`deadline-reminders`, `discovery-refresh`).
- [x] Worker/scheduler tests pass.
- [x] Scheduled/background scholarship discovery task implemented (controlled
  fixture source, no scraping) and deadline-reminder task implemented; tested
  in-process.
- [ ] Live worker/beat execution against Redis/PostgreSQL verified. [N/T]

## CI/CD
- [x] `.github/workflows/ci.yml` (SHA-256-safe `actions/checkout@v7`; ruff,
  mypy, `lint-imports`; full pytest; worker/extension tests; frontend
  typecheck/lint/Vitest/build; compose config + backend image build).
- [x] CI workflow verified green through pushed `develop` HEAD `896e787`:
  fixes `e2a83c1..57d93be` and docs `ee1e48f` passed runs `52990332068` /
  `52991606678`; final fixes `5943620`, `0ca4cf9` plus docs `cc0d691` passed
  run `52996922535`; docs `896e787` passed run `52997345414`. The latest runs
  succeeded for all five jobs (`backend`, `workers`, `frontend`, `extension`,
  `docker-build`); edits after `896e787` are not yet CI-confirmed.
- [x] Prior post-audit CI runs were also green: `6469602` (run `52671689275`),
  `acf1072`, `6c58786`, `cdc026c`, and `b19dd97`; `1ac37ee` failed mypy and was
  fixed in `acf1072`. Previously documented green state: `dfb66a0`, runs
  `52257692977` / `52257700677`; earlier runs `52257212574` / `52257219025`
  covered `7581e95`.
- [ ] Branch protection / required reviewers configured. [N/T] (never bypass)

## Security
- [x] Security model documented; authn/authz/ownership/injection/submission
   invariants tested.
- [ ] Dependency vulnerability scan (pip-audit/npm audit) in CI. [N/T]
- [ ] Container image vulnerability scan. [N/T]

## AI / external integrations
- [ ] Real LLM provider connection verified (Model 15 implements a
  configurable provider factory with deterministic default and an
  OpenAI-compatible adapter; no live call was verified). [N/T]
- [ ] External scholarship-source integrations verified (Model 11 uses the
  controlled fixture adapter; no scraping). [N/T]

## Frontend / extension
- [x] Next.js frontend typecheck, lint, Vitest (28 tests) and production build
  verified locally (20 static pages). `npm run format:check` still flags 62
  pre-existing files (CRLF/style drift).
- [ ] Next.js production deployment smoke-tested. [N/T]
- [x] Chrome extension manifest/security invariants tested.

## Final acceptance
- [x] PR #44 and PR #45 merged/closed (2026-12-28); existing PR #46/#47 merge
  commits are on remote `origin/main` (`36a7f9b`, `ebc59e7`). Audit work is
  committed on `develop` through pushed HEAD `896e787`; local `main` was not
  modified by the audit. Branch snapshot at audit (before this docs commit):
  local `main` is `87f0a41` (0 ahead/16 behind `origin/main`), remote
  `origin/main` is `ebc59e7`, and `develop`/`origin/develop` are identical at
  `896e787` (18 commits ahead of local `main`; 4 ahead/2 behind `origin/main`,
  merge base `ee1e48f`).
- [x] Local full suite green: **267 passed, 0 failed**, 4 non-failing warnings
  (SQLite/in-process tests; `pytest -q`), **44 worker tests**, and
  **8 migration/schema tests**; frontend typecheck/lint/28 Vitest tests/build
  pass. Changed backend files pass `ruff format --check`; repo-wide check flags
  16 pre-existing untouched files.
- [x] CI confirmed green through `896e787` (`cc0d691` run `52996922535` and
  `896e787` run `52997345414`, all five jobs); edits after `896e787` are not
  yet CI-confirmed. Prior post-audit run `6469602` (`52671689275`) was also
  green.
- [ ] Production deployment performed and smoke-tested. [N/T]
- [ ] Restore drill and rollback rehearsed. [N/T]

> This checklist is a static artifact. It must be marked complete only after the
> corresponding runtime steps are actually performed and verified.