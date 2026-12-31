# ScholarAI

An AI-powered autonomous scholarship platform that discovers, verifies, matches, and assists students with fully funded Master's scholarship applications worldwide.

## Current status

All 22 models are implemented on `develop` (Models 01–22) with automated
backend, worker, extension, deployment-readiness, and frontend tests. The
latest automated audit fixed verified defects in Models 11, 15, 16, 17, 20,
assessment/matching CSRF and persistence, and web GET requests; see
[`docs/development/FINAL_ACCEPTANCE_REPORT.md`](docs/development/FINAL_ACCEPTANCE_REPORT.md)
for per-model evidence and the single acceptance verdict.

- **Backend (`apps/api/`):** FastAPI app factory, `/api/v1` routes for
  authentication, profiles, academic fields/records, professional records,
  language qualifications, documents, profile completion, scholarship
  discovery/verification, eligibility assessment, matching, application
  preparation/approval, AI orchestration, notifications, and dashboard
  aggregation. Typed fail-fast configuration, SQLAlchemy 2.x + Alembic
  (migration head `0015`, 44 metadata tables), structured JSON logging with
  redaction, RFC 7807 problem-details errors, restricted CORS/trusted hosts,
  `/healthz` + `/readyz`, and CSRF protection on session-authenticated writes.
- **AI orchestration (Model 15):** configurable provider factory
  (`LLM_PROVIDER=deterministic` by default; `openai_compatible` requires
  `LLM_MODEL`, `LLM_BASE_URL`, and env-only `LLM_API_KEY`), validated workflow
  steps, structured outputs, bounded failures/usage logging, and deterministic
  eligibility/matching decisions. A live external provider call is not verified.
- **Discovery and workers (Models 11, 20):** controlled fixture-based discovery
  pipeline (no scraping) with scheduled sweep task and deadline-reminder task;
  Celery app with seven queue routes, bounded retries, dead-lettering, and
  graceful shutdown. Live Celery/Beat/Redis execution is not verified.
- **Frontend (`apps/web/`):** Next.js App Router + React + strict TypeScript +
  Tailwind CSS with authentication, profile/records/document/field/language
  forms, dashboard pages consuming real `/api/v1/dashboard/*` data, and
  Vitest/RTL/axe tests.
- **Chrome extension (`extension/`):** Manifest V3 assistant with minimal
  permissions and manifest/security invariant tests; not loaded in a real
  Chrome browser here.
- **Infrastructure (`workers/`, `infrastructure/`, compose files):** non-root
  multi-stage Dockerfiles, local Compose stack (PostgreSQL 16, Redis 7,
  migrate, API, worker, scheduler, web), and production compose override.
  Static tests exist; Docker/PostgreSQL/Redis runtime is **NOT VERIFIED**.

## Implementation gaps kept explicit

- Real LLM provider calls and external scholarship-source integrations are not
  runtime-verified (deterministic/fixture adapters are exercised instead).
- Application submission remains `Submission Unconfirmed` by design; there is
  no portal submission adapter.
- No production deployment has been executed; secret-manager wiring,
  vulnerability scanning, live PostgreSQL RLS/permission verification, Redis,
  Docker runtime, live Celery/Beat, browser extension execution, and a full
  browser E2E journey are **NOT VERIFIED**.

## Getting started

- **Backend:** [`docs/development/BACKEND_SETUP.md`](docs/development/BACKEND_SETUP.md)
- **Database:** [`docs/development/DATABASE_SETUP.md`](docs/development/DATABASE_SETUP.md)
- **Frontend:** [`docs/development/FRONTEND_SETUP.md`](docs/development/FRONTEND_SETUP.md)
- **Workers / Compose infrastructure:** [`docs/development/WORKER_AND_INFRASTRUCTURE_SETUP.md`](docs/development/WORKER_AND_INFRASTRUCTURE_SETUP.md)
- **Deployment runbook:** [`docs/deployment/DEPLOYMENT_RUNBOOK.md`](docs/deployment/DEPLOYMENT_RUNBOOK.md)
- **Production readiness checklist:** [`docs/deployment/PRODUCTION_READINESS_CHECKLIST.md`](docs/deployment/PRODUCTION_READINESS_CHECKLIST.md)
- **Final acceptance report:** [`docs/development/FINAL_ACCEPTANCE_REPORT.md`](docs/development/FINAL_ACCEPTANCE_REPORT.md)
- **Model tracker:** [`docs/development/MODEL_COMPLETION_TRACKER.md`](docs/development/MODEL_COMPLETION_TRACKER.md)
- **Architecture index:** [`docs/architecture/README.md`](docs/architecture/README.md)

## Architecture baseline

The Phase 1 architecture baseline follows the primary reference
[`docs/reference/Scholarship Platform Architecture and Technical Design.pdf`](docs/reference/Scholarship%20Platform%20Architecture%20and%20Technical%20Design.pdf),
with clearly marked proposals for gaps where the project brief extends the PDF.

### Architecture documents

| # | Document |
|---|---|
| 01 | [Project overview](docs/architecture/01-project-overview.md) |
| 02 | [System architecture](docs/architecture/02-system-architecture.md) |
| 03 | [System diagrams](docs/architecture/03-system-diagrams.md) |
| 04 | [Database design](docs/architecture/04-database-design.md) |
| 05 | [API design](docs/architecture/05-api-design.md) |
| 06 | [AI agent architecture](docs/architecture/06-ai-agent-architecture.md) |
| 07 | [Security and privacy](docs/architecture/07-security-and-privacy.md) |
| 08 | [Deployment architecture](docs/architecture/08-deployment-architecture.md) |
| 09 | [Project structure](docs/architecture/09-project-structure.md) |
| 10 | [Development roadmap](docs/architecture/10-development-roadmap.md) |
| 11 | [Architecture decisions](docs/architecture/11-architecture-decisions.md) |
| 12 | [Risks and open questions](docs/architecture/12-risks-and-open-questions.md) |

### Baseline at a glance

- **Architecture:** modular monolith (enforced module boundaries) + separate
  Celery background worker processes + independent Chrome extension (Manifest V3).
- **Stack:** Next.js / React / TypeScript web app; Python / FastAPI backend;
  PostgreSQL (with RLS and full-text search); Redis + Celery + Celery Beat;
  S3-compatible object storage (local folder adapter for development); MV3
  extension.
- **Scope:** Master's-only, fully funded opportunities worldwide; uncertain
  funding is labelled **Funding Needs Verification**, never treated as verified;
  documents are always optional.
- **AI safety:** scoped orchestration workflow with deterministic rules for
  eligibility; no agent can approve or submit.
- **Approval:** an application version is immutable and hash-bound;
  "Approve & Apply" is single-use, expires after 24 hours, and is voided by any
  material change or readback mismatch; unclear submission results are
  **Submission Unconfirmed** and never auto-retried.

## Validation summary

Verified locally on SQLite / in-process ASGI / Node (see the final acceptance
report for exact commands and counts):

- Backend/workers: `pytest -q` **267 passed, 0 failed** with 4 non-failing
  warnings (Starlette TestClient deprecation and duplicate Celery test-task
  names; SQLite/in-process ASGI); worker suite **44 passed**; `ruff check
  apps/api/src workers tests` clean; changed files pass `ruff format --check`
  (repo-wide check still flags 16 pre-existing untouched files); `mypy` clean
  (168 files); `import-linter` 1 contract kept.
- Migration head `0015`, 44 metadata tables; 8 migration/schema tests pass,
  including offline SQL and downgrade coverage.
- Worker registration/routing/Beat validated in-process: 3 worker tasks,
  7 queue routes, and 2 Beat jobs (`deadline-reminders`, `discovery-refresh`).
- Frontend (`apps/web/`): `npm run typecheck`, `npm run lint`, `npm test`
  (**28 passed**, 4 files), and `npm run build` (20 static pages) pass;
  `npm run format:check` still flags 62 pre-existing files (CRLF/style drift).
- GitHub Actions CI: green through pushed `develop` HEAD `896e787` — run
  `52996922535` on `cc0d691` and run `52997345414` on `896e787` each succeeded
  for all five jobs (`backend`, `workers`, `frontend`, `extension`,
  `docker-build`); earlier runs on `ee1e48f` (`52990332068` / `52991606678`)
  and `6469602` (`52671689275`) were also green. Edits after `896e787` are not
  yet CI-confirmed.
- Branch snapshot at audit (before this docs commit): `develop` and
  `origin/develop` are identical at `896e787`
  (0 ahead/0 behind); local `main` is `87f0a41` (0 ahead/16 behind
  `origin/main`); remote `origin/main` is `ebc59e7`; `develop` versus
  `origin/main` is 4 ahead/2 behind (merge base `ee1e48f`).
- **Not verified here:** PostgreSQL/Redis/Docker runtime, live Celery/Beat,
  real LLM provider calls or external scholarship sources, Chrome extension in
  a browser, browser E2E journey, production deployment, and real submission.
