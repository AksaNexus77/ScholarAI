# 09 — Project Structure

> **Status:** Phase 1 architecture baseline — draft for approval. This describes the **planned** repository layout; Model 01.2 has created only an empty scaffold of these paths plus `.env.example`, `.gitignore`, and `docs/development/PROJECT_STRUCTURE.md` (no application code, runtime configuration, or migrations yet).
> **Primary reference:** PDF §3 (modular monolith layout), §4 (agents), §7 (extension), §9 (API/contracts), §10/§13 (tests, scripts, infrastructure).

## 1. Repository shape

One **monorepo** holds the web app, backend monolith (API + workers + scheduler from one Python package/image), Chrome extension, shared contracts, infrastructure, tests, scripts, and docs. This keeps `public.py` contracts, event schemas, DB models/migrations, agent schemas, and API/extension command schemas versioned together.

```text
scholarai/
├── README.md
├── .env.example
├── .gitignore
├── docker-compose.yml
├── pyproject.toml                      # Python project, tooling, pytest/lint/type config (proposed location)
├── apps/
│   ├── web/                            # Next.js / React / TypeScript / Tailwind / accessible components
│   │   ├── app/                        # routes, layouts, dashboard sections
│   │   ├── components/                 # shared accessible UI components
│   │   ├── features/                   # feature modules (discovery, applications, profile, ...)
│   │   ├── lib/                        # API client (generated types), hooks, formatting
│   │   ├── public/
│   │   ├── package.json
│   │   └── ... (Next.js config, tsconfig, tests)
│   ├── api/                            # Python modular monolith
│   │   ├── src/
│   │   │   └── scholar/
│   │   │       ├── main.py             # FastAPI app factory / ASGI entry
│   │   │       ├── core/               # config, logging, db session, security, outbox, errors
│   │   │       ├── modules/
│   │   │       │   ├── identity/
│   │   │       │   ├── profiles/
│   │   │       │   ├── documents/
│   │   │       │   ├── scholarships/
│   │   │       │   ├── assessment/
│   │   │       │   ├── applications/
│   │   │       │   ├── browser/
│   │   │       │   ├── notifications/
│   │   │       │   ├── ai/
│   │   │       │   ├── audit/
│   │   │       │   └── admin/
│   │   │       └── ...                 # shared kernel only (no cross-module domain imports)
│   │   ├── migrations/                 # Alembic env.py + versions/
│   │   └── tests/                      # optional co-located API tests (see tests/ root)
│   └── chrome-extension/               # TypeScript Manifest V3 extension (independent package)
│       ├── manifest.json
│       ├── background/                 # service worker: poll, state guard, alarms
│       ├── content/                    # inspect/fill/select/readback on bound HTTPS origin
│       ├── popup/                      # pairing code, status, revoke
│       ├── shared/                     # shared command types (generated), messaging
│       └── ...
├── workers/                            # thin Celery entry points; imports scholar.*
│   ├── celery_app.py                   # Celery app, queue routing, Beat schedule
│   ├── tasks/                          # thin idempotent tasks calling module public/application services
│   └── schedules.py                    # periodic task definitions (deadline sweeps, outbox, sweeper)
├── packages/
│   └── shared-contracts/               # OpenAPI spec, JSON Schemas, generated TS types
│       ├── openapi.json                # generated from FastAPI; committed + drift-checked in CI
│       ├── commands/                   # browser command payload schemas (typed enum)
│       └── generated/                  # generated TS types consumed by web + extension
├── infrastructure/
│   ├── docker/                         # Dockerfiles (monolith image, web) + entrypoints (proposed)
│   ├── compose/                        # optional compose profiles/overrides (proposed)
│   ├── proxy/                          # TLS proxy config (proposed)
│   └── ...                             # deployment manifests / IaC per chosen platform
├── scripts/
│   ├── seed.py                         # roles, taxonomy, demo data
│   ├── generate_contracts.*            # OpenAPI/TS type generation + drift check
│   ├── backup.*                        # DB + object storage backup
│   └── restore.*                       # restore + deletion replay helper
├── tests/
│   ├── integration/                    # real PostgreSQL/Redis tests (constraints, RLS, repos, jobs)
│   ├── e2e/                            # Playwright web + extension flows against fake portal
│   ├── security/                       # two-user isolation, CSRF, upload, SSRF, approval replay, injection
│   ├── fake_portal/                    # multi-page fake scholarship portal app/fixtures
│   └── ai_cases/                       # recorded LLM outputs, fixed AI workflow cases
├── docs/
│   ├── architecture/                   # this Phase 1 baseline (01–12) + README index
│   ├── development/                    # development standards and project structure guide
│   ├── reference/                      # source PDF baseline
│   ├── adr/                            # per-decision ADR files added as decisions are accepted (proposed)
│   ├── api/                            # API implementation guides, error catalogue, contract notes
│   ├── security/                       # security/privacy implementation guides and checklists
│   ├── runbooks/                       # deploy, restore, incident, revocation, rotation (later phases)
│   └── design/                         # UI/UX and detailed design notes (later phases)
└── .github/
    ├── workflows/                      # CI/CD pipelines (proposed; GitHub Actions per PDF)
    └── ISSUE_TEMPLATE/                 # issue templates (placeholder added in Model 01.2)
```

> Exact config file placement (e.g., `pyproject.toml` at root vs `apps/api/`) is an implementation detail to settle in Phase 2; the boundaries above are the architecture contract.

## 2. Backend monolith layout

### 2.1 One package, three process roles

- Code lives under `apps/api/src/scholar/` (import package `scholar`).
- `workers/` imports `scholar`; `apps/api` does not import `workers` except shared Celery app/bootstrap if needed through a neutral place (proposed: put the Celery app in `scholar` or a `workers` package that thin tasks call; never import task modules into API request paths).
- Entry points:
  - API: `apps/api/src/scholar/main.py` → FastAPI `app` (uvicorn/gunicorn in container).
  - Worker: `workers.celery_app` (Celery worker).
  - Scheduler: `workers.celery_app` (Celery Beat, one replica).
- Docker build uses one monolith image containing `scholar` + `workers` + migrations; API/worker/scheduler commands differ. Playwright browser binaries, if needed for public JS-only fetch, are added only to the worker image variant (proposed).

### 2.2 Module layout (repeated for all 11 modules)

```text
apps/api/src/scholar/modules/<module>/
├── __init__.py
├── public.py            # ONLY cross-module import surface: DTOs, service interfaces, event contracts
├── api/
│   ├── router.py        # FastAPI router for /api/v1/... paths owned by the module
│   └── schemas.py       # Pydantic request/response schemas
├── application/
│   ├── services.py      # use cases, transaction boundaries, authorization context, outbox writes
│   └── handlers.py      # event subscribers; idempotent
├── domain/
│   ├── models.py        # entities/value objects, invariants, pure rules
│   └── rules.py         # e.g., eligibility rules, hash canonicalization, state transitions
├── infrastructure/
│   ├── models.py        # SQLAlchemy table mappings for tables OWNED by this module
│   ├── repositories.py  # user-scoped queries; RLS-friendly transactions
│   └── adapters.py      # module-specific external adapters (e.g., object storage, email)
└── tests/               # unit tests beside the module (PDF: unit tests beside each module)
```

**Module ownership map** (details in [02 — System architecture §4](02-system-architecture.md#4-modular-monolith-module-catalogue)):

| Module | Own tables (from 04) | Key public surface examples |
|---|---|---|
| `identity` | `users`, `roles`, `user_roles`, `user_sessions`, `one_time_tokens` | `get_current_user`, `require_fresh_session`, registration/login/session services, export/delete orchestration hook, `user.*` events |
| `profiles` | `student_profiles`, `academic_records`, `language_qualifications`, `skills`, `experiences`, `academic_fields`, `preferred_fields` | Profile/fact queries (`ProfileFactsV1`), field taxonomy search, preference updates, events |
| `documents` | `student_documents`, `document_versions` | Store/retrieve document versions, signed URL issuance, scan/extraction state transitions, requirement match facts |
| `scholarships` | `scholarships`, `scholarship_cycles`, `scholarship_sources`, `scholarship_claims`, `scholarship_fields`, `scholarship_requirements`, `scholarship_funding`, `portal_policies` | Catalogue queries, claim/source recording with validation, verification apply/conflict, policy lookup, deadline sweeps |
| `assessment` | `eligibility_assessments`, `scholarship_matches` | `assess(user, cycle)`, `refresh(user, reason)`, matches queries, gap queries, events |
| `applications` | `applications`, `application_versions`, `application_fields`, `application_documents`, `application_approvals`, `submission_records` | Application lifecycle, immutable version creation/hashing, approval creation/voiding, submission recording, student status updates |
| `browser` | `browser_connections`, `browser_commands` | Pairing code/token, command queue, result/readback handling, revocation, expiry sweeper |
| `notifications` | `notifications` | Notification creation from events, list/mark read, unread count |
| `ai` | `agent_workflows`, `agent_tasks`, `agent_logs` | Workflow orchestration, budgets, LLM adapter, schema registry/retries, admin/AI activity queries, step registration API |
| `audit` | `audit_logs` | Append-only `record(event)` service, restricted query for admin/compliance |
| `admin` | none (owns review queue items conceptually — proposed storage via `admin_review_items` or workflow flags; see 12) | Review queue, job overview/retry, portal policy management, public-interface-only orchestration |

> **Open schema note:** the PDF lists no dedicated review-queue table. A proposed `admin_review_items` table (or reuse of workflow/task review state + claims conflict fields) must be settled before Phase 4 (see [12](12-risks-and-open-questions.md)).

### 2.3 Boundary rules (enforced by `import-linter`)

1. Cross-module imports only via `<module>.public` or published events. No importing another module's `infrastructure`, `domain`, `application`, or `api` internals.
2. Dependency directions match [02 §4.3](02-system-architecture.md#43-allowed-dependency-direction) / [03 Diagram 2](03-system-diagrams.md#2-backend-module-dependencies); `ai` imports no business module.
3. `domain/` has no I/O/framework imports (no FastAPI, SQLAlchemy, HTTP clients); it is pure business logic.
4. `api/` never touches repositories or ORM directly; it calls `application/`.
5. One module owns each table; other modules query through public interfaces (no cross-module joins). Reporting views, if needed, use explicit read models in the owning module.
6. All outbox writes happen in the same transaction as the state change; use the shared `core/outbox.py` helper (the only cross-cutting persistence primitive).
7. Events are versioned plain schemas with IDs only (no document contents or secrets).
8. Import-linter contracts live in config and fail CI on violation.

### 2.4 Agents live inside modules + `ai`

- Agent steps are functions with typed Pydantic input/output registered with `ai` (PDF: modules register agent steps; e.g., Document Agent step in `documents`, Verification step in `scholarships`, Application drafting in `applications`, Browser planning in `browser`; `assessment` registers deterministic Eligibility/Matching steps; `notifications` has deterministic handlers).
- `ai` owns the state machine, task persistence, budget enforcement, LLM adapter, schema validation/retries, and logging contract. It never imports those modules.
- Each agent step module exports its registration function/DTO via `public.py` (or an explicit bootstrap registration in `main.py`/worker startup), so dependency direction stays `browser → applications → ai`, `scholarships → ai`, etc.
- Agent registration metadata (allowed tools, schemas, max attempts, timeout, budget) lives beside the step and is validated at startup.

## 3. Contracts and generated code

- **OpenAPI 3.1** generated from FastAPI routes into `packages/shared-contracts/openapi.json`; committed.
- **TypeScript types** generated from OpenAPI for `apps/web` and `apps/chrome-extension`; no hand-written duplicate DTOs.
- **Browser command schemas** (shared JSON Schema or TypeScript + Pydantic mirror) define the 7 command kinds and result payloads; both server and extension validate; generation/drift check in CI (`scripts/generate_contracts.*`).
- **Event schemas** live with the owning module's `public.py` (or a shared events module) and are versioned; outbox payloads reference exact schema versions.
- **DB schema** owned by Alembic migrations in `apps/api/migrations`; table models stay in module `infrastructure/models.py` (or a shared metadata import registry) so Alembic autogenerate sees all tables without violating runtime boundaries. A migration must import metadata from every module's infrastructure only at migration time/build tooling — runtime boundary still holds (document the accepted exception in config if needed).

## 4. Frontend layout (`apps/web`)

```text
apps/web/
├── app/
│   ├── (auth)/login, register, verify-email, forgot-password, reset-password
│   ├── (dashboard)/
│   │   ├── layout.tsx                  # shell: navigation + notifications
│   │   ├── page.tsx                    # Overview
│   │   ├── scholarships/               # Scholarship Discovery
│   │   ├── applications/               # Application Management + review/approval screens
│   │   ├── notifications/
│   │   ├── profile/                    # My Profile + academic records/languages/skills/experiences
│   │   ├── documents/                  # My Documents (optional uploads)
│   │   ├── fields/                     # Preferred Academic Fields
│   │   ├── browser/                    # Browser Connection
│   │   ├── ai-activity/                # AI Agent Activity
│   │   └── settings/                   # Settings and Security
│   └── layout.tsx
├── components/                         # buttons, dialogs, tables, status badges, form fields
├── features/<domain>/                  # React query hooks, feature components, client state
├── lib/                                # API client using generated types, error handling, formatting
└── tests/                              # Vitest + React Testing Library; e2e in root tests/e2e
```

- Dashboard has the **10 sections** in the brief (Overview, Scholarship Discovery, Application Management, Notifications, My Profile, My Documents, Preferred Academic Fields, Browser Connection, AI Agent Activity, Settings and Security) — see [01 §4.9](01-project-overview.md#49-notifications-dashboard-ai-activity-admin-and-audit-fr-notif-fr-ui-fr-ai-fr-admin-fr-audit).
- All data comes from `/api/v1` using generated types; no direct DB/storage access; no secrets in client bundles.
- Design baseline: clean minimal light theme first, primary blue `#2563EB`, orange reserved for main action, Plus Jakarta Sans; status text labels; visible focus; ≥ 44 px targets; contrast ≥ 4.5:1.
- Web auth session is cookie-based; browser never stores session tokens in localStorage.

## 5. Chrome extension layout (`apps/chrome-extension`)

```text
apps/chrome-extension/
├── manifest.json                       # MV3; permissions: storage, alarms, scripting; host_permissions added per portal at runtime/optional
├── background/
│   ├── service-worker.ts               # polling (alarms), token handling, origin guard, message routing
│   └── api-client.ts                   # typed API calls (browser endpoints only)
├── content/
│   ├── inspector.ts                    # find labeled fields, build page snapshot
│   ├── executor.ts                     # fill/select/attach/next/readback/submit commands
│   └── guards.ts                       # HTTPS origin check, low-confidence stop, no guessing
├── popup/                              # enter pairing code, status, revoke/disconnect, error display
├── shared/                             # generated command types, validation
└── tests/                              # unit tests (Vitest); e2e harness via root tests/e2e/fake_portal
```

- Independent package and toolchain; never imports Python code, never calls an LLM, never executes remote code; no `history`, `cookies`, `debugger`.
- Host permissions are requested only for the portal origin an application targets; content scripts only act on that origin when a command is active.
- Optional build-time host permission list for known allowed portals must still respect per-origin verification at runtime.

## 6. Workers and scheduling layout (`workers/`)

- **Thin tasks only:** parse envelope → load workflow/task state through `ai`/owning module services → call agent/step → persist result. No business rules in task definitions.
- Queue routing by job family: `research`, `verification`, `documents`, `assessment`, `ai`, `notifications`, `maintenance` (proposed).
- Beat schedule definitions only in `workers/schedules.py`/`celery_app.py`: outbox dispatch, deadline sweeps, lease sweeper, expiry cleanups, optional source refresh.
- Every task accepts `workflow_id`/`task_id`/`idempotency_key` (or a system dedupe key) and is safe to redeliver; submit is never a retryable task.
- Worker bootstrap registers agent steps and validates config at startup; failures fail fast.

## 7. Tests layout

| Location | Contents | Tooling (PDF) |
|---|---|---|
| `apps/api/src/scholar/modules/*/tests/` | Unit tests for domain rules, hashing, state transitions, agent schemas | pytest |
| `tests/integration/` | Repositories against real PostgreSQL + Redis; constraints; RLS; outbox; migrations; two-user isolation | pytest + service containers |
| `tests/security/` | CSRF, auth/session, upload, SSRF, approval replay/expiry, cross-user `404`, prompt injection effects | pytest + fake services |
| `tests/ai_cases/` | Recorded responses per agent; invalid output ×2 → review; quote-not-on-page; budget exhaustion | pytest with fake LLM adapter; live run separated and paid |
| `tests/fake_portal/` | Multi-page fake portal: normal fill, upload, CAPTCHA pause, changed layout, lost response | Playwright |
| `tests/e2e/` | Web journeys + extension load/flows against fake portal | Playwright |
| `apps/web` | Component/feature tests | Vitest + React Testing Library |
| `apps/chrome-extension` | Unit tests for guards/executors | Vitest (proposed) |

- **Never** submit to real scholarship portals in automated tests.
- No test result is reported unless it was actually executed (PDF testing rule).

## 8. Docs and decision records

- `docs/architecture/01–12` + `README.md`: current architecture baseline (this set).
- `docs/reference/`: immutable reference PDFs.
- `docs/adr/`: one file per accepted/superseded decision (`NNNN-title.md`) copied/expanded from [11 — Architecture decisions](11-architecture-decisions.md), with status, context, decision, alternatives, consequences; ADR index in README.
- `docs/runbooks/`: operational procedures (deploy/rollback, restore, incident, token revocation, secret rotation, account deletion).
- `docs/design/`: UI/UX flows, wireframes, accessibility notes, fake portal spec (later phases).
- Update docs in the same PR that changes boundaries, schema, statuses, agents, or contracts. Mermaid blocks must be validated.

## 9. Conventions for contributors (planned)

| Area | Convention |
|---|---|
| Python | Type hints everywhere; Pydantic v2 for API/agent/contracts; SQLAlchemy 2.x style; `ruff`/formatter + type checker (proposed mypy/pyright); synchronous or async consistently chosen in Phase 2 (FastAPI supports both; recommend async SQLAlchemy or sync sessions with threadpool — decide in Phase 2 ADR). |
| Naming | `snake_case` Python / DB; `PascalCase` React components/TS types; `camelCase` TS variables; endpoint paths plural nouns; event names `entity.past_tense`; DB values lowercase snake codes. |
| Imports | Never cross module boundaries except `public.py`; enforce import-linter in CI. |
| Errors | RFC 7807 problem details via shared helper; stable `code` values; no stack traces to clients. |
| Transactions | One use case = one transaction; state change + outbox in same transaction; no external network calls inside DB transactions. |
| Migrations | One linear Alembic history; reviewed; expand → migrate → contract; tested empty + previous release. |
| Jobs | Idempotent; envelope with `schema_version`/`idempotency_key`; log tokens/cost; bounded retries; never auto-retry submit. |
| Frontend | Accessible components (Radix-based), server/client boundaries explicit, generated API types, no business rules duplicated in UI where server must enforce. |
| Extension | Manifest V3; minimal permissions; typed commands only; no eval/remote code; origin guard before any DOM action. |
| Secrets | Never commit; `.env.example` names only; secret manager in production. |
| Tests | New behavior has a failing test first (TDD where practical); security/isolation tests for trust-boundary changes; no fake pass reports. |
| Docs | ADR for hard-to-reverse choices; update diagrams; cite requirement IDs; mark proposals clearly. |

## 10. Current repository status (Phase 1)

- **Exists in the repository:** documentation — `README.md`, `docs/architecture/*`, `docs/development/DEVELOPMENT_STANDARDS.md`, `docs/development/PROJECT_STRUCTURE.md`, `docs/reference/Scholarship Platform Architecture and Technical Design.pdf` — plus the Model 01.2 empty directory scaffold (tracked with `.gitkeep`), root `.env.example`, and `.gitignore`.
- **Still not implemented (by design):** all application code, dependency/toolchain manifests, Docker Compose/Dockerfiles/proxy configuration, runtime configuration, database migrations, shared contracts, tests, scripts, infrastructure manifests, and CI workflows. See [docs/development/PROJECT_STRUCTURE.md](../development/PROJECT_STRUCTURE.md) for the scaffold and planned locations.
- **Remaining Phase 1B / approval:** after baseline approval, continue foundation bootstrap (toolchain, Compose, CI, contracts, fake-portal prototype) per [10 — Development roadmap](10-development-roadmap.md); Phase 2 begins only after the Phase 1B demo and explicit owner go-ahead.
