# ScholarAI — Project Structure

> **Status:** This guide began as the Model 01 scaffold map; Models 01–22 are now implemented on `develop` (migration head `0015`, 44 metadata tables), including business modules, authentication, database migrations, workers, Chrome extension, scripts, and CI workflows. The layout and environment-variable inventory below remain authoritative; see [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md) for audit status and runtime-verification gaps.
> **Source of truth:** [09 — Project structure](../architecture/09-project-structure.md) defines the planned monorepo layout and module boundaries; [DEVELOPMENT_STANDARDS.md](DEVELOPMENT_STANDARDS.md) defines folder, naming, testing, configuration, security, and workflow rules. If this guide and those documents disagree, fix the drift in the same PR; changing a boundary requires updating the architecture docs and, for a hard-to-reverse choice, adding an ADR.

## 1. Layout decisions and template adaptation

Model 01.2 supplies a template layout (`frontend/`, `backend/`, `extension/`, 14 backend module folders, and related areas). Before implementation began, the repository already contained an architecture baseline ([09 — Project structure](../architecture/09-project-structure.md)) and adopted development standards ([DEVELOPMENT_STANDARDS.md](DEVELOPMENT_STANDARDS.md)) that define a planned monorepo layout (`apps/web`, `apps/api`, `apps/chrome-extension`, `workers`, `packages/shared-contracts`, `tests`, and `docs`) and 11 backend modules. Creating both layouts would produce duplicate, contradictory trees.

This foundation adopts the existing planned layout and maps every template area to it. Proposals and open decisions in the architecture baseline remain **Proposed** until the owner approves them; this scaffolding does not promote any open decision.

### 1.1 Template-to-repository mapping

| Requested template area | Adopted repository path | Rationale |
|---|---|---|
| `frontend/` | `apps/web/` | Existing architecture and standards place the single Next.js / React / TypeScript dashboard under `apps/web`. |
| `backend/`, `backend/app/` | `apps/api/` with import package `apps/api/src/scholar/` | Existing modular-monolith layout uses one Python package and one deployable backend image with three process roles. |
| `backend/tests/` | `apps/api/tests/`, module-local `tests/`, and root `tests/` | Matches the architecture test locations in [09 §7](../architecture/09-project-structure.md). |
| `extension/` | `apps/chrome-extension/` | Independent Manifest V3 TypeScript package per [09 §5](../architecture/09-project-structure.md). |
| `workers/` | `workers/` | Thin Celery entry points and task adapters importing `scholar`; separate processes, not microservices. |
| `infrastructure/` | `infrastructure/` | Shared infrastructure area for Docker, Compose, proxy, deployment, and monitoring configuration. |
| `docs/api/`, `docs/security/` | `docs/api/`, `docs/security/` | Created for API and security implementation guides beyond the architecture baseline. |
| `docs/decisions/` | `docs/adr/` | Existing architecture and standards use `docs/adr/NNNN-title.md` for decision records; no duplicate decisions folder. Existing `docs/architecture/`, `docs/development/`, and `docs/reference/` are retained. |
| Shared code (`shared/`) | `packages/shared-contracts/` for cross-language contracts; `apps/api/src/scholar/core/` for the backend shared kernel; each module's `public.py` for cross-module interfaces | Shared code is limited to genuinely shared/generated contracts and the narrow cross-cutting kernel; there is no generic `shared/` dumping ground. |
| `scripts/`, `.github/workflows/`, `.github/ISSUE_TEMPLATE/`, `.env.example`, `.gitignore`, `README.md` | Same paths at repository root | Standard tooling and repository entry points. |

### 1.2 Current layout

Implemented in Model 01:

```text
scholarai/
??? .dockerignore
??? .env.example
??? .gitignore
??? .python-version
??? README.md
??? docker-compose.yml                   # db, redis, migrate, api, worker, scheduler, web
??? pyproject.toml
??? apps/
?   ??? api/
?   ?   ??? alembic.ini
?   ?   ??? migrations/                  # env.py + empty versions/ (no business tables yet)
?   ?   ??? src/scholar/
?   ?   ?   ??? main.py                  # create_app factory + entry point
?   ?   ?   ??? core/                    # config, logging, db, health
?   ?   ?   ??? api/v1/                  # versioned health router
?   ?   ?   ??? modules/                 # 11 module packages (empty __init__.py only)
?   ?   ??? tests/
?   ??? web/                             # app/, components/, lib/, public/, tests/ + Next.js/Tailwind/TS configs
?   ??? chrome-extension/                # placeholder skeleton (.gitkeep)
??? workers/                             # celery_app.py, base.py, envelope.py, schedules.py, signals.py, tasks/system.py
??? infrastructure/
?   ??? docker/                          # backend.Dockerfile, web.Dockerfile, postgres/init-app-role.sql
??? tests/
?   ??? workers/                         # Celery app, retry, submit-never-retry, shutdown-signal tests
?   ??? infrastructure/                  # Compose/Dockerfile static validation tests
?   ??? ai_cases/, e2e/, fake_portal/, integration/, security/  # placeholders (.gitkeep)
??? packages/shared-contracts/           # placeholder skeleton (.gitkeep)
??? docs/
?   ??? adr/                             # README + 0001 synchronous SQLAlchemy session strategy (Proposed)
?   ??? architecture/                    # 01-12 baseline
?   ??? development/                     # standards, structure, backend/frontend/worker setup guides
??? .github/                             # workflows/ci.yml + ISSUE_TEMPLATE/ placeholder
```

`infrastructure/compose/`, `infrastructure/proxy/`, `infrastructure/deployment/`, and `infrastructure/monitoring/` remain empty placeholders. `.gitkeep` is removed wherever real files landed.

## 2. Area responsibilities

| Path | Purpose |
|---|---|
| `.github/workflows/` | GitHub Actions CI in `ci.yml` (ruff, mypy, import-linter, pytest, worker/extension tests, frontend typecheck/lint/Vitest/build, Compose config, backend image build); see [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md) for verified CI runs. |
| `.github/ISSUE_TEMPLATE/` | Issue templates for GitHub workflow. Empty placeholder; templates are added with workflow tooling. |
| `.env.example` | Committed reference for documented environment variable names, comments, and safe local-development examples only. Never holds real secrets. |
| `.gitignore` | Keeps local env files, secrets, caches, build output, and test artifacts out of Git while preserving `.env.example`. |
| `README.md` | Project entry point, architecture baseline links, development guide links, and current status. |
| `apps/web/` | Next.js / React / TypeScript dashboard; presentation and client state only. |
| `apps/api/` | Python modular-monolith backend package, migrations, and API-level tests. |
| `apps/chrome-extension/` | Independent TypeScript Manifest V3 browser extension package. |
| `workers/` | Thin Celery worker and scheduler entry points; separate processes using the monolith package. |
| `packages/shared-contracts/` | Versioned, generated or shared API and browser-command contracts consumed across web, API, and extension. |
| `infrastructure/` | Docker, Compose, TLS proxy, deployment manifests, and monitoring configuration; no application logic. |
| `scripts/` | Future developer/operator automation (seed, contract generation/drift checks, backup/restore); no scratch files or secrets. |
| `tests/` | Cross-cutting integration, security, AI-case, e2e, and fake-portal test assets. |
| `docs/` | Architecture baseline, development guides, reference PDF, ADR decision records, and API/security/design/runbook docs. |

### 2.1 Frontend (`apps/web/`)

The frontend is the single student/admin web dashboard. It calls only `/api/v1` through an API client using generated types, never accesses the database or object storage directly, and never contains secrets or authoritative business rules that the server must enforce.

| Path | Responsibility |
|---|---|
| `apps/web/app/` | Next.js routes, layouts, and dashboard sections (auth, Scholarship Discovery, Application Management, Notifications, Profile, Documents, Preferred Academic Fields, Browser Connection, AI Agent Activity, Settings and Security). |
| `apps/web/components/` | Shared accessible UI components (buttons, dialogs, tables, status badges, form fields; Tailwind/Radix-based later). |
| `apps/web/features/` | Domain feature modules: feature components, hooks, client state/query logic, and feature-specific service calls under `features/<domain>/`. |
| `apps/web/lib/` | API client using generated types, error handling, formatting, and genuinely shared frontend utilities/types/hooks. |
| `apps/web/public/` | Static assets served by Next.js. |
| `apps/web/tests/` | Vitest + React Testing Library component/feature tests; browser e2e tests live under root `tests/e2e/`. |

Template folders `hooks/`, `services/`, `types/`, `utils/`, and `styles/` were intentionally not created as separate top-level directories. Hooks and feature-specific services live beside their feature under `features/<domain>/`; shared API types come from `packages/shared-contracts/generated/`; styling uses Tailwind and colocated component/global styles. Add a dedicated folder only when a real shared need and the architecture rules justify it.

### 2.2 Backend (`apps/api/`)

The backend is one Python modular monolith (package `apps/api/src/scholar/`) built into one backend image and started in three process roles: HTTP API (`python -m scholar.main`), Celery worker (`workers.celery_app`), and single Celery Beat scheduler. It owns PostgreSQL access, business rules, authorization, and workflow state. No microservices exist or may be introduced without a new ADR.

| Template location | Repository location | Responsibility |
|---|---|---|
| `backend/app/api/` | Each module's future `api/router.py` and `api/schemas.py`; app assembly in future `src/scholar/main.py` | HTTP routes and request/response schemas stay owned by modules; there is no monolithic root `api/` package. |
| `backend/app/core/` | `apps/api/src/scholar/core/` | Shared cross-cutting infrastructure only: typed config, logging, database session helper, security helpers, outbox, error types. No business rules and no module imports. |
| `backend/app/shared/` | Shared kernel in `src/scholar/core/`; cross-module interfaces through owning modules' `public.py`; shared schemas/events via module contracts and `packages/shared-contracts/` | No generic `shared/` dumping ground. Every shared item needs a specific narrow owner and purpose. |
| `backend/app/database/` | `apps/api/migrations/` for Alembic configuration (`apps/api/alembic.ini`, `apps/api/migrations/`); table models and repositories in each module's future `infrastructure/`; session in `core/` | One database, one linear migration history, one owning module per table; no cross-module joins or private repository access. |
| `backend/app/modules/` | `apps/api/src/scholar/modules/<module>/` | 11 domain modules — see §2.3. |
| `backend/app/ai/orchestration/`, `ai/agents/` | `apps/api/src/scholar/modules/ai/` plus agent-step registration in owning modules | AI orchestration, workflow/task persistence, budgets, LLM adapter, schema validation, and step registry live inside the `ai` module. Agents are typed functions, not services or containers. |
| `backend/tests/` | Module `tests/`, `apps/api/tests/`, and root `tests/` | See §2.7 for test placement. |

#### 2.2.1 Backend module catalogue (template concepts → 11 modules)

The template's 14 module names map onto the 11 architecture modules. Do not create separate `auth`, `users`, `academics`, `fields`, `verification`, `eligibility`, `matching`, or `approvals` module directories.

| Module directory | Owned domain responsibility | Template concepts absorbed |
|---|---|---|
| `identity` | Accounts, authentication, roles, sessions, one-time tokens | `auth`, `users` |
| `profiles` | Student profile, academic records, language qualifications, skills, experiences, academic field taxonomy, preferred fields | `profiles`, `academics`, `fields` |
| `documents` | Document versions, metadata, extraction/scan state, private storage references | `documents` |
| `scholarships` | Scholarship catalogue, cycles, sources, claims/evidence, requirements, funding, portal policies; verified records workflow | `scholarships`, `verification` |
| `assessment` | Deterministic eligibility assessments, gaps, and scholarship matching | `eligibility`, `matching` |
| `applications` | Application lifecycle, immutable versions, hash-bound approvals, submission records | `applications`, `approvals` |
| `browser` | Extension pairing, browser connections, queued commands, result/readback handling | `browser` |
| `notifications` | In-app notification creation from events, list/mark-read, unread counts | `notifications` |
| `ai` | Persisted workflow orchestration, agent tasks/logs, budgets, LLM provider adapter, schema registry/retries | AI orchestration layer and agents |
| `audit` | Append-only audit log and restricted audit queries | Cross-cutting audit needs |
| `admin` | Review queue, job operations, portal-policy administration through public interfaces only | Administrative operations |

#### 2.2.2 Module boundaries and layering

Each module directory exists now; its layers and files are added only as real implementation starts (no empty placeholder code):

```text
apps/api/src/scholar/modules/<module>/
├── __init__.py
├── public.py          # only cross-module import surface: DTOs, service interfaces, event contracts
├── api/               # router.py, schemas.py
├── application/       # services.py (use cases, transactions, authorization context), handlers.py
├── domain/            # models/entities, pure rules/invariants (no I/O or framework imports)
├── infrastructure/    # SQLAlchemy models, repositories, external adapters
└── tests/             # module unit tests
```

Rules enforced when code lands:

1. Cross-module access is allowed only through another module's `public.py` or published events. Never import another module's private `infrastructure/`, `domain/`, `application/`, or `api/` internals, and never query another module's tables directly.
2. Dependencies follow the approved module graph; `ai` imports no business module. Business modules register their agent steps through the public registration contract.
3. `domain/` stays pure (no FastAPI, SQLAlchemy, HTTP, or storage imports); `api/` calls `application/` and never touches repositories or ORM sessions directly.
4. One module owns each table; state changes and outbox writes share one transaction. Event payloads carry IDs and versioned schemas, not document contents or secrets.
5. Agents live inside the AI orchestration layer of the monolith as schema-validated functions and cannot approve, consume an approval, or submit an application.
6. `import-linter` contracts enforce these boundaries in CI once tooling is wired; review must not waive violations ad hoc.
7. Adding or removing a module changes the architecture baseline and requires architecture-doc updates plus owner approval (and an ADR for hard-to-reverse choices).

### 2.3 Shared contracts (`packages/shared-contracts/`)

This package contains only genuinely shared or generated cross-language contracts:

- `commands/`: browser command payload/result schemas shared between API and extension (typed command kinds only).
- `generated/`: generated TypeScript types consumed by `apps/web` and `apps/chrome-extension`.
- `openapi.json`: future committed OpenAPI 3.1 spec generated from FastAPI routes.

Generated files are never hand-edited; scripts regenerate them and CI checks drift. Do not place generic utilities, business logic, or Python runtime code here. Python-internal shared interfaces stay in `scholar/core/` or module `public.py`; cross-language shared data requires a contract here.

### 2.4 Workers and scheduling (`workers/`)

Workers are thin, idempotent adapters started as separate processes from the same backend codebase/image as the API. They are not microservices: they have no separate database, no independent API, and no business logic.

| Template location | Repository location | Notes |
|---|---|---|
| `tasks/` | `workers/tasks/` | Thin task functions: parse the job envelope, call module/AI services, persist result. |
| `scheduler/` | `workers/celery_app.py` and `workers/schedules.py` (Celery Beat, one scheduler replica) | Beat schedule definitions only; no separate `scheduler/` directory. |
| `queue/` | Queue routing in `workers/celery_app.py` (seven queues) | Queue names/routing are code configuration, not a separate folder. |
| `monitoring/` | `infrastructure/monitoring/` plus structured logs/metrics from the core | No worker-only monitoring folder now. |
| `tests/` | `tests/workers/`, `tests/integration/`, and `tests/infrastructure/` | Worker unit conventions/static infra checks now; integration covers jobs later. |

Every task must accept an idempotency/dedupe key, be safe to redeliver, and never auto-retry submission. Worker startup validates config and registers agent steps. The API must not import `workers` task modules in request paths.

### 2.5 Chrome extension (`apps/chrome-extension/`)

The extension is an independent TypeScript Manifest V3 package with its own toolchain, never importing Python code and never calling an LLM.

| Path | Responsibility |
|---|---|
| `apps/chrome-extension/background/` | Service worker: alarm polling, typed API client for `/api/v1/browser/*`, connection/token state, origin guard, message routing. |
| `apps/chrome-extension/content/` | Inspect/fill/select/attach/next/readback/submit executors and guards; acts only on the bound HTTPS portal origin; no token access, no guessing on low confidence. |
| `apps/chrome-extension/popup/` | Pairing-code entry, connection status, revoke/disconnect, error display. |
| `apps/chrome-extension/shared/` | Generated command types and validation/messaging helpers (the template's `types/` maps here). |
| `apps/chrome-extension/tests/` | Vitest unit tests for guards/executors; e2e runs live in root `tests/e2e/` with `tests/fake_portal/`. |

Security boundaries: minimal permissions (`storage`, `alarms`, `scripting`), no `history`/`cookies`/`debugger`/`<all_urls>`, per-origin host access only when approved, no remote code/eval, no CAPTCHA/OTP bypass, server-held command state, and explicit student approval plus server-side readback before submit. Manifest and source files are created in later implementation phases.

### 2.6 Infrastructure (`infrastructure/`)

| Path | Responsibility |
|---|---|
| `infrastructure/docker/` | `backend.Dockerfile` (same non-root image for migrate/api/worker/scheduler), `web.Dockerfile` (Next.js standalone), and `postgres/init-app-role.sql` (creates `NOBYPASSRLS` `scholar_app` role). |
| `infrastructure/compose/` | Reserved for future Compose overrides/profiles; canonical local stack lives in root `docker-compose.yml`. |
| `infrastructure/proxy/` | Future TLS reverse-proxy configuration (only the proxy is public; API/workers/storage stay private). |
| `infrastructure/deployment/` | Future deployment manifests/IaC once the hosting platform is chosen (open decision O-05). |
| `infrastructure/monitoring/` | Future dashboards, alerts, and observability configuration for API, queues, browser commands, backups, and cost. |

Root `docker-compose.yml` defines PostgreSQL 16, Redis 7 (AOF + noeviction), one-shot `migrate`, API, worker, scheduler, and web with localhost-only ports, healthchecks, and named volumes. No secrets, local env values, or business logic belong in infrastructure files. See [08 — Deployment architecture](../architecture/08-deployment-architecture.md).

### 2.7 Tests and fixtures

| Location | Content / later tooling |
|---|---|
| `apps/api/src/scholar/modules/<module>/tests/` | Module unit tests for domain rules, state transitions, hashing, and agent schema validation (pytest). Created with module implementation. |
| `apps/api/tests/` | Optional API-level tests (request/response schemas, authz, CSRF, error shapes) using pytest/FastAPI HTTP layer. |
| `tests/integration/` | Repositories against real PostgreSQL/Redis, constraints, RLS, outbox, migrations, job retries/leases. |
| `tests/security/` | Two-user isolation, CSRF, upload/malware, SSRF, approval replay/expiry, prompt-injection, redaction tests. |
| `tests/ai_cases/` | Recorded LLM outputs, fixed workflow cases, invalid output/retry/budget cases with fake LLM adapters. |
| `tests/fake_portal/` | Multi-page fake portal fixtures for extension/e2e (normal fill, upload, CAPTCHA pause, changed layout, lost response). |
| `tests/e2e/` | Playwright web + extension flows against the fake portal only. |
| `apps/web/tests/` | Vitest + React Testing Library component/feature tests. |
| `apps/chrome-extension/tests/` | Vitest unit tests for extension guards and executors. |

Backend, frontend, worker, and infrastructure static tests exist; integration, security, AI-case, fake-portal, and e2e suites remain future work. Never use real scholarship portals, real student data, or real credentials in tests; never report a test result that was not executed.

### 2.8 Documentation (`docs/`), scripts, and GitHub

| Path | Responsibility |
|---|---|
| `docs/architecture/` | Phase 1 architecture baseline (01–12) and index. |
| `docs/development/` | `DEVELOPMENT_STANDARDS.md`, this structure guide, and `BACKEND_SETUP.md`, `FRONTEND_SETUP.md`, `WORKER_AND_INFRASTRUCTURE_SETUP.md`; guides follow `UPPER_SNAKE_CASE.md`. |
| `docs/reference/` | Immutable primary reference PDF. |
| `docs/adr/` | `README.md` index plus `0001-synchronous-sqlalchemy-session-strategy.md` (status Proposed pending owner approval). This is the adopted location for the template's `docs/decisions/`. |
| `docs/api/` | API implementation guides, error catalogue, and contract usage notes (architecture design remains in `docs/architecture/05-api-design.md`). |
| `docs/security/` | Security/privacy implementation guides, threat-model updates, and review checklists (architecture baseline in `docs/architecture/07-security-and-privacy.md`). |
| `docs/runbooks/` | Future operational runbooks (deploy/rollback, restore, incident, revocation, rotation, account deletion). |
| `docs/design/` | Future UI/UX flows, wireframes, accessibility notes, and fake-portal specification. |

- `scripts/`: future automation only (`seed`, `generate_contracts`, `backup`, `restore` per [09 §1](../architecture/09-project-structure.md)); no committed scratch files or secrets.
- `.github/workflows/`: GitHub Actions CI workflow (`ci.yml`); `.github/ISSUE_TEMPLATE/`: future issue templates. No issue template, PR template, or CODEOWNERS file exists yet; workflow/PR rules remain in [DEVELOPMENT_STANDARDS.md §13–§15](DEVELOPMENT_STANDARDS.md).

### 2.9 Placeholder policy

- Empty directories contain only `.gitkeep` until real files land; remove `.gitkeep` when a directory gains tracked content.
- No fake implementations, empty classes/functions, placeholder endpoints, dependency manifests, duplicate configs, or unnecessary README files were created.
- No `LICENSE` file is added without owner approval.
- Every new file or folder must belong to a planned area in [09 — Project structure](../architecture/09-project-structure.md). A new top-level area requires updating 09 and owner approval in the same PR.

## 3. Configuration and environment

- **Single canonical example:** root `.env.example` lists only documented variable names, comments, and safe synthetic local-development values. It contains no real secrets.
- **Local env files:** `.env` and `.env.*` (except `.env.example`) are git-ignored by `.gitignore`. Never commit real credentials, portal passwords, API keys, or tokens anywhere in history.
- **Backend/workers:** all runtime configuration comes from environment variables validated at startup through one typed settings module, planned at `apps/api/src/scholar/core/config.py`. Business logic never calls `os.getenv` directly.
- **Web:** only non-secret runtime/build values via Next.js conventions (for example `NEXT_PUBLIC_*` for public origins/flags); no keys or tokens in client bundles.
- **Extension:** no secrets; stores only its revocable connection token in `chrome.storage` at runtime, never in repository configuration.
- **Production:** secrets come from the platform secret manager, not plain `.env` files or container images.

| Configuration group | Documented variables (examples) | Notes |
|---|---|---|
| Runtime | `SCHOLAR_ENV`, `SCHOLAR_LOG_LEVEL`, `SCHOLAR_BASE_URL`, `SCHOLAR_WEB_ORIGIN` | `SCHOLAR_ENV` must explicitly distinguish local/CI/staging/production; final enum spelling is fixed with the config implementation. |
| Database / Redis | `DATABASE_URL`, `DATABASE_APP_ROLE_URL`, `REDIS_URL` | Separate migration owner vs RLS-subject app role; Redis is ephemeral. |
| Storage | `OBJECT_STORAGE_ENDPOINT`; bucket/region/credential names pending | Local folder adapter in development; private S3-compatible storage in production. |
| Auth/session | `SESSION_PEPPER`, `CSRF_SECRET`, `SESSION_IDLE_TTL` | Secrets via secret manager in production; duration format validated by config. |
| Extension | `EXTENSION_TOKEN_TTL` | Lifetime is open decision O-09; pairing code TTL is fixed at 5 minutes. |
| LLM / search | `LLM_PROVIDER` (`deterministic` default or `openai_compatible`), `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`, `SEARCH_API_KEY`; per-user/day budget names pending | Owner/user-supplied keys (A4); provider/model/base URL share the same names as `.env.example`. Budget names remain pending O-03. Keys are never logged or returned. |
| Email | Names pending decision O-04 | Provider/domain not yet chosen. |
| Observability | `OTEL_EXPORTER_OTLP_ENDPOINT`, `SENTRY_DSN`, `SENTRY_ENVIRONMENT` | PII scrubbing enforced; no secrets in logs. |
| Limits | Names pending config implementation | Upload size, fetch limits, queue concurrency, and rate limits per docs 05 and 07. |

Change rule: adding, renaming, or removing an environment variable updates the typed config schema, `.env.example`, [DEVELOPMENT_STANDARDS.md](DEVELOPMENT_STANDARDS.md) §11 (if naming/lifecycle rules change), [08 — Deployment architecture §1.1](../architecture/08-deployment-architecture.md), Compose/CI/deployment config, and tests in the **same PR**.

## 4. How to add a module or feature

### 4.1 Adding a backend module (requires architecture approval)

1. Confirm the capability cannot belong to an existing module. The 11 modules are the baseline; adding or renaming one changes architecture and requires owner approval plus updates to [02 — System architecture](../architecture/02-system-architecture.md), [09 — Project structure](../architecture/09-project-structure.md), related diagrams, and an ADR for the boundary change.
2. Create `apps/api/src/scholar/modules/<new_module>/` with `__init__.py`, `public.py`, `api/`, `application/`, `domain/`, `infrastructure/`, and `tests/` as implementation begins.
3. Implement pure rules in `domain/`, adapters/models in `infrastructure/`, use cases in `application/` (transaction boundaries and outbox), and routers in `api/`. Export only the intended cross-module surface from `public.py`.
4. Register the module's router/settings/agent steps in bootstrap, add or update `import-linter` contracts, and demonstrate allowed dependency direction.
5. Update affected architecture/database/API/security docs, contracts, `.env.example` (if config changed), and tests in the same PR.

### 4.2 Adding a feature or other change

| Change type | Where it belongs | Required alongside the change |
|---|---|---|
| Backend domain rule/use case | Owning module's `domain/`, `application/`, `infrastructure/`, `api/` | Module unit tests; authorization and transactions; updated module/API docs. |
| New or changed endpoint | Owning module's `api/router.py` and `schemas.py` | Regenerate OpenAPI/TypeScript contracts; API/contract and security tests; update [05 — API design](../architecture/05-api-design.md) if the contract baseline changes. |
| New table/column | Owning module's `infrastructure/models.py`; migration in `apps/api/migrations/` | Update [04 — Database design](../architecture/04-database-design.md); migration + RLS/two-user isolation tests; expand-migrate-contract plan. |
| Background job | Thin task in `workers/tasks/` calling module/AI services | Idempotency key, retry/lease behavior, queue route; integration tests; never auto-retry submit. |
| Agent step | Owning module's step registration + `modules/ai/` schemas/orchestration | Recorded-output and budget/retry tests in `tests/ai_cases/`; update [06 — AI agent architecture](../architecture/06-ai-agent-architecture.md) if behavior changes. |
| Web feature | `apps/web/features/<domain>/`, route in `apps/web/app/`, shared UI in `apps/web/components/` | Generated API types, Vitest/RTL tests in `apps/web/tests/`, e2e when user journey changes, accessibility checks. |
| Extension capability | Typed command contract in `packages/shared-contracts/commands/`; `background/`, `content/`, `popup/`, `shared/` | Unit tests in `apps/chrome-extension/tests/`, fake-portal/e2e coverage, security review (security-sensitive change). |
| Environment variable | Typed config schema; root `.env.example` | Update 08 §1.1, standards §11 if rules change, Compose/CI/deployment, and tests in same PR. |
| Documentation/decision | Matching `docs/` area | ADR for hard-to-reverse decisions; keep links, anchors, diagrams, and index entries valid. |

### 4.3 Adding files or directories

- Follow the naming rules in [DEVELOPMENT_STANDARDS.md §6–§7](DEVELOPMENT_STANDARDS.md): lowercase paths, `snake_case` Python packages, `kebab-case` web/route folders, `PascalCase.tsx` components, `UPPER_SNAKE_CASE.md` for root/development docs.
- Do not create generic dumping grounds (`utils.py`, `helpers.py`, `common/`, `services/`) without a narrow, documented purpose.
- Keep shared code minimal: cross-language contracts go in `packages/shared-contracts/`; backend cross-cutting helpers in `scholar/core/`; cross-module interfaces in `public.py`; feature helpers stay local.
- A new folder outside the planned areas in [09](../architecture/09-project-structure.md) needs the architecture doc updated and owner approval in the same PR.
- Add `.gitkeep` only for an empty directory that genuinely needs tracking; delete it once real files exist.

### 4.4 Definition of done and checks

All implemented tooling gates must pass before merge: `pytest -q`, `mypy`, `ruff check`, `ruff format --check`, `lint-imports`, `pip check`, Alembic heads/history, plus `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test`, and `npm run build` in `apps/web/`:

- Directory guidance and new files match this guide, [09](../architecture/09-project-structure.md), and [DEVELOPMENT_STANDARDS.md](DEVELOPMENT_STANDARDS.md).
- Markdown links/anchors, headings, fenced code blocks, line endings (LF), and trailing whitespace validate; `git diff --check` is clean.
- No secrets or real credentials in the diff; `.env.example` contains only documented names and safe examples.
- Follow the issue/branch/commit/PR workflow in [DEVELOPMENT_STANDARDS.md §13–§15](DEVELOPMENT_STANDARDS.md); link the tracking Issue, target the active `model/*` integration branch, and do not report unrun checks or self-approve/merge without required review.

## 5. Current status and next steps

- **Implemented (Model 01):** FastAPI backend foundation, Next.js frontend foundation (10 placeholder routes), Celery worker/scheduler foundation with system ping task, local Docker Compose/Dockerfile infrastructure, tests, `.env.example`, ADR 0001 (proposed), and setup guides.
- **Still pending (planned locations above):** business modules and their tables/migrations, authentication, extension package, generated contracts, seed/backup scripts, TLS proxy/deployment/monitoring configs, CI workflows, issue/PR templates, fake-portal prototype, and Playwright e2e tests.
- **Known environment limitation:** Docker is not installed in the authoring environment, so Compose runtime startup is validated statically only; smoke-test with `docker compose up --build` on a Docker-enabled host.
- **Workflow:** feature branches target `model/01-foundation`; Model 02 (`model/02-database`) must not start until Model 01 is merged into `develop`. Architecture baseline and open decisions remain **Proposed** until owner approval.
