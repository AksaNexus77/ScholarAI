# ScholarAI

An AI-powered autonomous scholarship platform that discovers, verifies, matches, and assists students with fully funded Master's scholarship applications worldwide.

## Current status (Model 01 foundation)

Model 01 establishes the runnable foundation. It is **not** the full product: business modules, authentication, database tables/migrations, AI/agent workflows, document processing, Chrome extension, and CI workflows do not exist yet.

- **Backend (`apps/api/`):** FastAPI app factory, `/api/v1` versioning, typed fail-fast configuration, SQLAlchemy + Alembic setup (no business tables yet), `/healthz` + `/readyz`, structured JSON logging with redaction, RFC 7807 problem-details errors, restricted CORS/trusted hosts, and pytest suite.
- **Frontend (`apps/web/`):** Next.js App Router + React + strict TypeScript + Tailwind CSS, accessible responsive shell/navigation, all 10 route placeholders with loading/error/not-found states, typed RFC 7807 API client, and Vitest/RTL/axe tests.
- **Workers and infrastructure (`workers/`, `infrastructure/`, `docker-compose.yml`):** Celery app with Redis broker, seven queue routes, minimal system ping task, versioned job envelope, bounded transient-only retries (submit-class tasks never retried), dead-letter redacted logs, graceful shutdown hooks, non-root multi-stage Dockerfiles, and a local Compose stack (PostgreSQL 16, Redis 7, migrate, API, worker, scheduler, web).
- **Docs and decisions:** backend/frontend/worker setup guides, updated `.env.example`, deployment/structure/standards alignment, and ADR 0001 (proposed).

Model 02 (`model/02-database`) remains blocked until Model 01 is merged into `develop`.

## Getting started

- **Backend:** [`docs/development/BACKEND_SETUP.md`](docs/development/BACKEND_SETUP.md)
- **Frontend:** [`docs/development/FRONTEND_SETUP.md`](docs/development/FRONTEND_SETUP.md)
- **Workers / Compose infrastructure:** [`docs/development/WORKER_AND_INFRASTRUCTURE_SETUP.md`](docs/development/WORKER_AND_INFRASTRUCTURE_SETUP.md)
- **Repository structure:** [`docs/development/PROJECT_STRUCTURE.md`](docs/development/PROJECT_STRUCTURE.md)
- **Development standards:** [`docs/development/DEVELOPMENT_STANDARDS.md`](docs/development/DEVELOPMENT_STANDARDS.md)
- **Architecture index:** [`docs/architecture/README.md`](docs/architecture/README.md)
- **Decisions and open questions:** [`docs/adr/README.md`](docs/adr/README.md), [`docs/architecture/12-risks-and-open-questions.md`](docs/architecture/12-risks-and-open-questions.md)

## Architecture baseline (Phase 1 — draft for approval)

The Phase 1 architecture baseline follows the primary reference [`docs/reference/Scholarship Platform Architecture and Technical Design.pdf`](docs/reference/Scholarship%20Platform%20Architecture%20and%20Technical%20Design.pdf), with clearly marked proposals for gaps where the project brief extends the PDF.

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

- **Architecture:** modular monolith (11 modules, enforced boundaries) + separate Celery background worker processes + independent Chrome extension (Manifest V3).
- **Stack:** Next.js / React / TypeScript web app; Python / FastAPI backend; PostgreSQL (with RLS and full-text search); Redis + Celery + Celery Beat; S3-compatible object storage; TypeScript MV3 extension.
- **Scope:** Master's-only, fully funded opportunities worldwide; uncertain funding is labelled **Funding Needs Verification**, never treated as verified; documents are always optional.
- **AI safety:** 10 scoped agents inside a persisted orchestration state machine; deterministic rules decide eligibility; no agent can approve or submit.
- **Approval:** an application version is immutable and hash-bound; "Approve & Apply" is single-use, expires after 24 hours, and is voided by any material change or readback mismatch; unclear submission results are **Submission Unconfirmed** and never auto-retried.

## Validation summary

- Backend/workers: `pytest -q` (backend, worker, and infra static tests), `mypy` strict, `ruff check`/`format --check`, `import-linter`, `pip check`, Alembic heads/history, Celery app resolution.
- Frontend (`apps/web/`): `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test`, `npm run build`.
- Docker/Compose runtime startup is **not verified** in the authoring environment because Docker is not installed; static Compose/Dockerfile tests are included.
