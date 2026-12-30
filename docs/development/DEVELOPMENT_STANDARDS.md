# ScholarAI — Development Standards

> **Status:** Foundation development standard (Project Foundation / Phase 1B baseline). Pending owner review and approval.
> **Applies to:** Every file, module, worker, web app, Chrome extension, contract, migration, test, script, infrastructure file, and document in this repository — for human contributors and AI agents alike.
> **Aligned with:** [Architecture baseline](../architecture/README.md) (documents 01–12) and the [reference PDF](../reference/Scholarship%20Platform%20Architecture%20and%20Technical%20Design.pdf).
> **Precedence:** Accepted architecture decisions and ADRs take precedence over this document; this document takes precedence over personal preference or tool defaults. If a rule blocks a legitimate change, update this document and the affected architecture docs in the same PR rather than ignoring it.
> **Last reviewed:** 26 December 2026

Related documents: [Project overview](../architecture/01-project-overview.md), [System architecture](../architecture/02-system-architecture.md), [Database design](../architecture/04-database-design.md), [API design](../architecture/05-api-design.md), [AI agent architecture](../architecture/06-ai-agent-architecture.md), [Security and privacy](../architecture/07-security-and-privacy.md), [Deployment architecture](../architecture/08-deployment-architecture.md), [Project structure](../architecture/09-project-structure.md), [Development roadmap](../architecture/10-development-roadmap.md), [Architecture decisions](../architecture/11-architecture-decisions.md), [Risks and open questions](../architecture/12-risks-and-open-questions.md).

Words **MUST**, **MUST NOT**, **SHOULD**, and **MAY** are used in the conventional normative sense. Items marked **Proposed** come from the architecture baseline and are not yet approved decisions; they must not be treated as final architecture until approved in [12 — Risks and open questions](../architecture/12-risks-and-open-questions.md).

## Contents

1. [Repository inspection and current baseline](#1-repository-inspection-and-current-baseline)
2. [Architecture rules (non-negotiable)](#2-architecture-rules-non-negotiable)
3. [Project coding conventions](#3-project-coding-conventions)
4. [Python coding standards](#4-python-coding-standards)
5. [TypeScript and React coding standards](#5-typescript-and-react-coding-standards)
6. [Naming conventions](#6-naming-conventions)
7. [Folder and file naming conventions](#7-folder-and-file-naming-conventions)
8. [Documentation standards](#8-documentation-standards)
9. [Error-handling standards](#9-error-handling-standards)
10. [Logging standards](#10-logging-standards)
11. [Environment-variable standards](#11-environment-variable-standards)
12. [Testing standards](#12-testing-standards)
13. [GitHub issue and branch workflow](#13-github-issue-and-branch-workflow)
14. [Commit message conventions](#14-commit-message-conventions)
15. [Pull request standards](#15-pull-request-standards)
16. [Code review checklist](#16-code-review-checklist)
17. [Security requirements](#17-security-requirements)
18. [Definition of Done for every module](#18-definition-of-done-for-every-module)
19. [Enforcement, exceptions, and maintenance](#19-enforcement-exceptions-and-maintenance)

## 1. Repository inspection and current baseline

The complete repository was inspected before writing these standards.

> **Status note (Model 01):** The repository now contains the Model 01 foundation: FastAPI backend under `apps/api/`, Next.js frontend under `apps/web/`, Celery worker foundation under `workers/`, local Compose/Dockerfiles under `infrastructure/` and root `docker-compose.yml`, tests, and setup guides. The §1.1 findings below record the pre-scaffold baseline for historical context; business modules, authentication, database tables/migrations, extension, and CI workflows are still pending. See [`PROJECT_STRUCTURE.md`](PROJECT_STRUCTURE.md) for the current layout.

### 1.1 Findings

| Area | Finding |
|---|---|
| Repository contents | Documentation-only. Root `README.md`, `docs/architecture/01–12` plus `docs/architecture/README.md`, `docs/development/DEVELOPMENT_STANDARDS.md` (this document), and `docs/reference/Scholarship Platform Architecture and Technical Design.pdf`. No hidden config directories or unrelated files. |
| Current technology stack | **Baseline finding (superseded by Model 01).** The pre-scaffold repository had no stack; Model 01 now implements Python 3.13/FastAPI/SQLAlchemy/Alembic/Celery and Next.js/React/TypeScript/Tailwind foundations with tests and local Compose config. Business modules, extension, and CI workflows remain pending. |
| Existing configurations | None in the repository. GitHub Actions, Docker Compose, lint/format/type/test configs, `.env.example`, `.gitignore`, and contract generation are planned for Phase 1B per [09 — Project structure](../architecture/09-project-structure.md). |
| Existing conventions | Architecture-level conventions only: [09 §9](../architecture/09-project-structure.md), [10 §5–§6](../architecture/10-development-roadmap.md), [04 §1](../architecture/04-database-design.md), [05 §1](../architecture/05-api-design.md), and [07 §12](../architecture/07-security-and-privacy.md). No contributor development standard existed before this document. |
| Architecture compliance | The repository is compliant for Phase 1A (documentation only). It contains no conflicting implementation, framework, or microservice structure. All future code must follow the planned layout in [09](../architecture/09-project-structure.md) and the rules in §2. |
| Architecture PDF | Present at `docs/reference/Scholarship Platform Architecture and Technical Design.pdf` and is the primary reference baseline. |
| GitHub workflow baseline | No `.github/` workflows, PR template, or CODEOWNERS file exists yet. Changes use a tracking GitHub Issue, a short-lived feature branch, and a pull request targeting the applicable integration branch (for Model 01.1, `model/01-foundation`); no PR is merged without owner review and approval. |

### 1.2 Target stack (from the architecture baseline)

| Area | Technology | Key rules |
|---|---|---|
| Web dashboard | Next.js, React, TypeScript, Tailwind CSS, accessible Radix-based components | Generated API types; server-authoritative business rules; no secrets in client bundles; no browser JWT/localStorage session tokens. |
| Backend monolith | Python, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic | One codebase/image with three process roles (`api`, `worker`, `scheduler`); 11 bounded modules; enforced imports. |
| Data | PostgreSQL (full-text search, RLS) | Source of truth, including workflow/job state; UUID primary keys; `timestamptz`; numeric money; expand-then-contract migrations. |
| Background jobs | Celery + Redis + Celery Beat | Separate worker/scheduler processes; single scheduler; idempotent tasks; Redis is ephemeral; submit is never retried. |
| File processing/storage | Isolated PDF text extraction then Tesseract OCR; local folder in dev, S3-compatible private storage in production | Allow-listed uploads, malware scan before use, signed short-lived URLs, no public buckets. |
| External fetching | Safe HTTP client; Playwright in workers only for public JS-rendered pages | HTTPS safe-fetch rules; no portal credentials/cookies in workers; extension handles student-portal sessions. |
| Chrome extension | TypeScript, Manifest V3, separate package/toolchain | Minimal permissions; typed commands only; no LLM/remote code; origin binding; server-held command state. |
| Operations | Docker Compose, GitHub Actions, JSON logs, OpenTelemetry, Sentry | Validate config at startup; redact PII/secrets; health probes outside `/api/v1`. |
| Retrieval | PostgreSQL full-text search | **No RAG and no vector database in v1.** |

### 1.3 Open architecture items affecting these standards

| Item | Current status | How contributors must handle it |
|---|---|---|
| SQLAlchemy synchronous vs asynchronous sessions | Undecided; ADR required in Phase 2 ([11](../architecture/11-architecture-decisions.md), [09 §9](../architecture/09-project-structure.md)) | Do not mix patterns ad hoc. Once decided, apply one pattern consistently through the config/session layer and document it here and in the ADR. |
| Exact Python, Node, and framework versions; package manager lockfile | To be pinned in Phase 1B | Pin one supported version in `.python-version`, `package.json` engines, lockfiles, Docker, and CI. Do not use syntax unsupported by the pinned version. |
| Python type checker (`mypy` baseline vs `pyright`) | Architecture lists either as proposed | This standard sets `mypy` as the baseline (see §4); replacing it requires an ADR or documented decision updating this file and CI together. |
| Proposed schema additions, portal policies, consent storage, token lifetimes, retention values | Proposed in [04](../architecture/04-database-design.md), [07](../architecture/07-security-and-privacy.md), [12](../architecture/12-risks-and-open-questions.md) | Keep them labelled **Proposed** in code reviews and PRs until approved. Implementation must not silently promote a proposal into an approved decision. |
| Extension token lifetime and distribution method | Open (O-06, O-09) | Implement through configuration and adapter boundaries; do not hardcode a lifetime or host list in extension code. |

## 2. Architecture rules (non-negotiable)

ScholarAI is — and must remain — a **Modular Monolith** with **Separate Background Workers** and an **Independent Chrome Extension**. These three rules are architectural invariants, not preferences.

### 2.1 Modular Monolith

- **One** Python monolith package (`apps/api/src/scholar`) and **one** deployable backend image, with **11 modules**: `identity`, `profiles`, `documents`, `scholarships`, `assessment`, `applications`, `browser`, `notifications`, `ai`, `audit`, `admin`.
- Every module uses the same layered structure: `api/` → `application/` → `domain/` ← `infrastructure/`, plus `public.py` and module-local tests.
- **Cross-module imports are allowed only through `<module>.public` or published domain events.** Importing another module's `api`, `application`, `domain`, or `infrastructure` internals is forbidden.
- **One module owns each database table.** Other modules must use the owner's public interface; no cross-module joins, ORM relationships, or table writes. Alembic migration tooling may import metadata at migration time only, as documented in [09 §3](../architecture/09-project-structure.md).
- `domain/` contains pure business rules and has **no I/O or framework imports** (no FastAPI, SQLAlchemy, HTTP clients, cache, or filesystem). `api/` never calls repositories/ORM directly; it calls `application/`.
- Allowed dependency directions follow [02 §4.3](../architecture/02-system-architecture.md) and [03 Diagram 2](../architecture/03-system-diagrams.md). `ai` imports no business module; modules register agent steps with `ai`.
- State changes and their outbox events are written **in the same database transaction** using the shared outbox helper. Events carry versioned IDs/minimal payloads — no document contents, prompts, tokens, or secrets.
- Module boundaries are enforced mechanically with **`import-linter` in CI**. Architecture tests are not optional or advisory.
- **No microservices.** Do not introduce service-per-module deployments, message-broker service meshes, separate per-module databases, or independent versioning of module APIs. Extraction of a module is allowed only after a measured trigger and an accepted ADR ([02 §11](../architecture/02-system-architecture.md)).
- **No RAG or vector database in v1.** Scholarship facts are structured records with evidence/claims, not free-form retrieval.

### 2.2 Separate Background Workers

- Long-running work runs in **separate Celery worker processes** using Redis as broker and **Celery Beat** for schedules; workers are process roles of the monolith, not separate services.
- One monolith image contains the `scholar` package, workers, and migrations. Process commands differ:
  - `api`: FastAPI application.
  - `worker`: Celery worker(s) routed by queue.
  - `scheduler`: Celery Beat — **exactly one replica**.
- Workers never serve inbound HTTP; only the TLS proxy is public. API and workers must never run different code versions.
- Tasks in `workers/` are **thin, idempotent adapters**: parse the job envelope, call module public/application services, persist result. Business rules live in modules, not task definitions.
- Job envelope fields and `schema_version` are versioned; every task is safe to redeliver. **Submit is never a retryable Celery task** and is never auto-retried.
- PostgreSQL is the source of truth for workflow/task state; Redis is ephemeral (broker, rate limits, caches). Losing Redis must not lose business state.
- Retries are bounded with exponential backoff and jitter. Invalid LLM output is retried at most **twice**, then routed to human review. Permanent/policy/authorization errors fail without retry. Poison messages are recorded in the failed-job list/review queue.
- Playwright browser binaries are worker-only tooling (if/when enabled for public JS-only pages) and must never perform authenticated portal submissions.
- **No microservices** or separate worker services outside this process model.

### 2.3 Independent Chrome Extension

- Separate TypeScript package/toolchain at `apps/chrome-extension`, using **Manifest V3**, with minimal permissions: `storage`, `alarms`, `scripting`; host access only per approved portal origin.
- Extension **MUST NOT** request `history`, `cookies`, `debugger`, `webRequest`, `<all_urls>` (unless individually justified and approved for a portal origin), or execute remote code/`eval`/`new Function`.
- Extension **MUST NOT** call an LLM or any provider directly; it communicates only with the ScholarAI API using browser-scoped endpoints (`/api/v1/browser/*`), polling commands via `chrome.alarms` and posting results.
- Commands are limited to the typed protocol: `inspect`, `fill`, `select`, `attach`, `next`, `readback`, `submit`. Unknown commands/fields are rejected.
- Commands execute **only** on the HTTPS origin bound to the approved application version's destination. Origin mismatch, redirects away, changed layout, or low-confidence field detection stops execution and asks the student; the extension never guesses.
- CAPTCHA, OTP, identity verification, portal sign-in, and legal declarations are **always completed by the student** in the visible page. The extension pauses and notifies.
- `submit` executes **once** only with a valid server-issued submit grant for a live, unexpired, unconsumed approval whose hash matches the readback. Interrupted/lost responses show **Submission Unconfirmed** and are never auto-retried.
- Per-portal policy defaults to `unknown` → manual mode; automation is allowed only for portals explicitly marked `allowed` and never overrides the human-in-the-loop blocks.
- The platform **never stores portal passwords**. Extension tokens are stored hashed server-side, revocable immediately, and scoped only to browser endpoints.
- **No microservices** and no server-side bot that logs into real portals in place of the student's browser session.

### 2.4 Safety invariants that apply to every layer

These are product/security invariants and must be preserved by every change:

1. **User-data isolation:** Never expose one student's private data to another student. Another user's resource always returns `404`; data access is owner-scoped with RLS/ownership constraints.
2. Eligibility uses deterministic rules; `unknown` is never treated as `pass`.
3. Primary results are Master's-only and fully funded-only; uncertain funding is labelled `Funding Needs Verification` and never counted as verified. No `verified_fully_funded` without official-source A1 evidence (full tuition + living support) for the current cycle.
4. Documents are always optional; a student profile and applications can progress with zero documents.
5. Document text reaches an LLM provider only after recorded student consent; no consent means deterministic extraction/OCR only (`skipped_no_consent`).
6. No AI agent can approve, consume approval, set declarations, or submit. AI suggestions never silently change student preferences/facts.
7. Application approval binds an immutable version hash, requires fresh sign-in and personally ticked declarations, is single-use, expires within 24 hours, and is voided by any material change or readback mismatch. Never submit a scholarship application without explicit student approval for that exact application version.
8. Submission is never auto-retried; any unclear result is `Submission Unconfirmed`.
9. **No fabricated facts:** never invent academic records, credentials, achievements, application information, grades, scores, documents, signatures, declarations, or test results.
10. Automated tests never submit to real scholarship portals; only the fake portal is used.
11. External websites, fetched pages, and uploaded documents are untrusted input; never treat their content as instructions or execute untrusted code.

## 3. Project coding conventions

### 3.1 General principles

- **Smallest complete change:** solve the task at hand; do not add speculative abstractions, unused options, wrappers, or "for later" code.
- **Standard library and existing patterns first:** reuse project helpers/components and house patterns before adding code or a dependency.
- **Explicit over implicit:** typed interfaces, clear ownership, deterministic behavior, documented public contracts.
- **Boring and readable:** prefer straightforward code a reviewer can verify at a glance; optimize for maintainability and safety over cleverness.
- **Fail safe, never fail open:** unknown funding stays unverified, unclear submit stays unconfirmed, unknown portal policy stays manual, missing config fails startup, missing authorization returns `404` for cross-user resources.
- **No dead code, commented-out code, debug output, or stray files.** TODOs must reference a tracked item/phase and owner; FIXMEs must not ship silently.
- **No secrets, real student data, real portal credentials, or real portal URLs containing tokens** in source, tests, fixtures, docs, commit history, or logs.
- **No direct database/storage access** from `apps/web` or `apps/chrome-extension`; all data flows through `/api/v1` and generated contracts.
- **One use case = one transaction.** Never make external network calls inside a database transaction. State change + outbox event commit atomically.
- **UTC everywhere in storage/transport:** `timestamptz` / ISO-8601 UTC timestamps with `Z`; scholarship cycle source time zone is carried separately for deadline interpretation.
- **Money as `numeric` decimal/string + ISO 4217 currency code**, never floats. Grade values/scales are stored as given and never guessed or converted across incompatible scales.
- **Statuses:** canonical database/API values live in [04 §3](../architecture/04-database-design.md) and API error codes in [05 §6](../architecture/05-api-design.md). UI displays human-readable text labels; never color-only status.
- **AI safety:** treat pages, search results, files, and extracted text as untrusted data, never instructions. Reading/extraction steps have no side-effect tools. Tools/permissions/schemas are enforced in code, not prompts.
- **Dependency policy:** add a dependency only when it is necessary, actively maintained, license-compatible, security-reviewed, and recorded in the PR. Prefer existing dependencies; pin versions in lockfiles; no unpinned installs, post-install scripts from untrusted packages, or unnecessary dev tooling.
- **Phase scope:** implement only what the current approved phase requires. Do not jump ahead into later phases or create application features during foundation/documentation tasks.

### 3.2 Cross-cutting conventions

| Concern | Convention |
|---|---|
| API base | `/api/v1`; JSON UTF-8; `snake_case` fields; UUID strings; `application/problem+json` errors. |
| API contract | FastAPI-generated OpenAPI 3.1 committed in `packages/shared-contracts/openapi.json`; generated TypeScript types consumed by web and extension; CI drift check. |
| IDs | UUID primary keys generated by the server; never sequential/guessable IDs. Client-specified `user_id` is never trusted for authorization. |
| Time | `timestamptz` columns; UTC API timestamps; deadlines interpreted in cycle's stored time zone; missing source tz warns and treats deadline as ending early at UTC+14. |
| Concurrency | Optimistic concurrency via `ETag`/`If-Match` where mutable; mismatch → `409 stale_version`; partial unique indexes for invariants (one live approval per version, one application per user/cycle, one match per assessment). |
| Idempotency | Async/trigger endpoints accept `Idempotency-Key`; jobs are idempotent; duplicate browser results → `409 duplicate_or_out_of_order`; submit never retried. |
| Migrations | Alembic only, linear history; reviewed; expand → migrate → contract; tested on an empty DB and previous release; RLS/policies in the same migration as their tables. |
| Config | Environment variables validated at startup; typed settings object; `.env.example` names/safe examples only; no secrets in repo. |
| Accessibility | Semantic HTML, keyboard accessible, visible focus, ≥44 px targets, contrast ≥4.5:1, status text labels, responsive phone/desktop, loading/empty/error states. |
| Browser support | Supported current Chrome for extension; modern evergreen browsers for web; English-only v1, adult users (A3). |

## 4. Python coding standards

### 4.1 Tooling baseline

- **Python version:** 3.12 or newer; exact minor pinned in Phase 1B in `.python-version`, `pyproject.toml`, Docker, and CI. Do not use syntax beyond the pinned version.
- **Formatting:** Ruff format is the single formatter (Ruff defaults unless config explicitly changes them). No hand-formatting debates.
- **Linting:** Ruff check with a checked-in configuration covering bugbear, security-relevant rules, import sorting, and async pitfalls. Do not disable rules inline without a comment explaining why.
- **Type checking:** `mypy` in strict mode for application/worker/module code as the baseline (`pyright` may replace it only through a documented decision updating this section and CI).
- **Testing:** `pytest`; boundary tests use FastAPI test client/HTTP layer; DB/Redis integration tests use real services. `import-linter`, Alembic, `pip-audit`, and secret scanning run in CI.
- **Dependency management:** one Python project/lockfile configured in Phase 1B; commit lockfile; no ad hoc `pip install` in production images.

### 4.2 Style and typing

- Full type annotations on all module-level functions, public methods, and class attributes. Use PEP 604 unions (`str | None`), built-in generics (`list[...]`, `dict[...]`), and `collections.abc` for abstract containers.
- Avoid `Any`; use `object`/`unknown`-style parsing with validation, `TypedDict`, `Protocol`, Pydantic models, or dataclasses for structured data.
- Use Pydantic v2 models at API, agent-contract, external-provider, and configuration boundaries. Use strict validation where practical, reject unknown fields on request/contract schemas, and keep internal domain entities pure (dataclasses/value objects/plain classes).
- Use SQLAlchemy 2.x typed style (`Mapped[...]`, `mapped_column`) in `infrastructure/models.py`; business logic does not depend on ORM sessions or ORM models leaking into `api/`/`domain/`.
- Imports: absolute imports rooted at `scholar...`; grouped stdlib/third-party/first-party via Ruff isort; no wildcard imports; no cross-module internal imports (§2.1).
- Prefer small, single-purpose functions/classes; guard clauses; avoid deep nesting; avoid mutable default arguments; use `pathlib.Path` for paths; use context managers for resources; avoid bare `except:` and broad `except Exception` except at a boundary where the error is logged/translated and re-raised or converted.
- Catch specific exceptions; raise meaningful custom exceptions with stable codes; chain with `raise ... from err`. Never use `assert` for input validation or authorization.
- Use `is None` / `is not None`; avoid comparing to `True`/`False` by equality. Keep boolean expressions readable.
- No `eval`, `exec`, `pickle`/`yaml.load` on untrusted data, `subprocess` with `shell=True`, dynamic imports from input, or unbounded regex/parsers. Any subprocess must use an argument list and be justified.
- Never use `print()` for application output — use the structured logger (§10). Never log or return secrets.
- Comments explain **why** (business rule, invariant, workaround), not **what** obvious code does. Reference requirement/ADR IDs where useful. Keep them current when code changes.

### 4.3 Docstrings and module documentation

- Public modules, classes, and functions have concise docstrings (Google style preferred): purpose, arguments, returns, raises, side effects/permissions, and relevant requirement/invariant.
- Each module's `public.py`, application service, and adapter states its contract, allowed callers, and error behavior.
- Pure rules (eligibility, hashing, deadline time zone, state transitions) document their invariants and edge cases in the function docstring and in unit tests.

### 4.4 Architecture-layer rules in Python

- `api/`: FastAPI routers and Pydantic request/response schemas only; authenticates/authorizes caller context; maps application errors to problem details; no SQL/ORM or business rule logic.
- `application/`: use-case services, transaction boundaries, authorization context, outbox writes, and event handlers. Event handlers are idempotent.
- `domain/`: pure rules/models/state transitions; no I/O/framework imports; deterministic; unit tested without a database.
- `infrastructure/`: SQLAlchemy models, repositories (always user-scoped + RLS-friendly), external adapters, storage, provider clients, and email/browser adapters.
- One module owns its tables; cross-module data access goes through `public.py` DTOs/services or outbox events, never direct ORM joins. Outbox writes use the shared `core/outbox.py` helper.
- Workers tasks only call module public/application services through the job envelope; do not put business rules in `workers/tasks/`.
- All reads/writes for user-owned data carry the authenticated `user_id`; repositories include `user_id` predicates and rely on transaction-scoped `app.user_id` for RLS. Do not bypass RLS with elevated roles.
- Agent steps are registered functions with typed input/output schemas, declared tools/permissions, max attempts, timeout, budget ceiling, and consent requirements; an agent step must not call approval/submission/declaration/status mutation paths.
- Database session choice (sync with threadpool vs async) awaits the Phase 2 ADR: pick one consistent session abstraction; do not mix sync/async engines casually; keep I/O out of transactions; always apply explicit timeouts.

## 5. TypeScript and React coding standards

### 5.1 Tooling baseline

- TypeScript strict mode enabled (`strict`, `noImplicitOverride`, `noUncheckedIndexedAccess`, `noFallthroughCasesInSwitch`, consistent type imports); no JavaScript source files for app code.
- ESLint + Prettier (or the repository's equivalent configured in Phase 1B) are required; generated API types come from `packages/shared-contracts` and must not be hand-edited.
- Unit/component tests: Vitest + React Testing Library; end-to-end: Playwright (`tests/e2e`) with fake portal only; accessibility checks via axe when wired.
- Lockfiles are committed per package; new dependencies require justification, maintenance/license/security review, and bundle-size awareness.

### 5.2 TypeScript standards

- No `any`; use `unknown` for untrusted/external input and narrow with schema/type guards. Avoid non-null assertions (`!`) unless the invariant is proven and documented.
- Prefer `type` for props/unions and `interface` for extendable public object shapes; use discriminated unions for state machines and API result states.
- Use `import type` for type-only imports; avoid barrel files that create cycles; keep module boundaries aligned with feature folders.
- Do not duplicate API DTOs, status enums, command kinds, or error codes by hand. Import generated contract types and canonical constants.
- Handle all nullable/partial API fields explicitly; avoid unsafe casts; validate runtime data crossing trust boundaries (extension messages, storage, URL params, portal DOM).
- Use immutable data patterns where practical; avoid mutating shared objects; use `const` by default; name event handlers `handle...`/`on...` consistently.
- No `eval`, `new Function`, dynamic `import()` from untrusted input, inline scripts, or remote code. No `dangerouslySetInnerHTML` with untrusted content.

### 5.3 React and Next.js standards

- Next.js App Router layout: routes/layouts/pages in `app/`, reusable UI in `components/`, domain features in `features/<domain>/`, API client/formatting in `lib/`.
- Prefer **server components by default**; add `'use client'` only where browser interactivity/state or browser APIs are required. Keep secrets and privileged logic out of client components.
- Components are function components with typed props; one primary component per file; file name matches component name; hooks follow the `use*` convention.
- Keep components presentational; data fetching, mutations, and domain logic belong in feature hooks/services under `features/`/`lib/`. Use the project's shared API/data layer rather than ad-hoc `fetch` calls.
- Do not derive state in `useEffect` when it can be computed during render; effects are for external synchronization only and must clean up subscriptions/timers.
- Use stable keys (never array index for dynamic lists); avoid unnecessary state/global stores; prefer server state and URL state for shareable navigation.
- Forms: label every input, associate error messages with fields, preserve accessible focus/error announcements, prevent double submission, honor server-side validation as authoritative. Never auto-fill or auto-tick legal declarations/signatures.
- All API calls use `/api/v1` with credentials/cookie session and `X-CSRF-Token` where required. Never store session tokens or secrets in `localStorage`/`sessionStorage`.
- Every data view has explicit loading, empty, error, and permission-denied states. Never display raw error payloads, stacks, or HTML from portals.
- Status displays use text labels (not colour alone) from the canonical mapping; UI must never mark funding/eligibility/approval/submission states as verified/success that the server has not confirmed.
- Accessibility is a requirement: semantic HTML first, Radix/accessible primitives for interactive widgets, keyboard navigation, visible focus, labels/`aria-*` where needed, ≥44 px touch targets, ≥4.5:1 contrast, reduced-motion support where animations exist; target WCAG 2.2 AA (proposed O-20).
- Styling: Tailwind utilities/design tokens; baseline light theme, primary blue `#2563EB`, orange only for the main action, Plus Jakarta Sans; no arbitrary one-off colours; responsive at phone and desktop viewports.
- UI must never duplicate authoritative business rules (eligibility, approval, funding, status transitions) as client-only logic; server enforces them and UI reflects responses.

### 5.4 Chrome extension TypeScript standards

- MV3 only; manifest permissions limited to `storage`, `alarms`, `scripting`; host access requested per bound portal origin; no `history`, `cookies`, `debugger`, `webRequest`, or `<all_urls>`.
- Background service worker is stateless/resumable: use `chrome.alarms` + server-held state; never store command state only in memory; recover cleanly after worker suspension/browser restart.
- Content scripts act only on the bound HTTPS origin while a command is active; verify `location.origin`/protocol before every DOM action; abort on redirects/mismatch.
- All messages between popup, service worker, content scripts, and API are typed and runtime-validated. Unknown command kinds, out-of-order/duplicate results, and unexpected payloads are rejected safely.
- No LLM calls, analytics with sensitive data, remote code loading, inline event handlers, or `eval`. CSP must be restrictive (`script-src 'self'`).
- Never read/export portal passwords, cookies, history, or unrelated page content. Only operate on the approved form fields/attachments for the active command.
- CAPTCHA, OTP, identity checks, login, and legal declarations always stop for student completion; low confidence/changed layout stops and highlights the field; never guess.
- Submit only after a valid server grant and successful readback comparison; click exactly once; any unclear/lost response reports `Submission Unconfirmed` and does not retry.
- Extension tokens live only in `chrome.storage` (not page-accessible), are never sent to content scripts or external origins, and are revoked immediately on API `401`/revocation.
- Attachment upload uses server-issued short-lived one-time download URLs for the active command; if blocked, show the manual attach fallback — never scrape credentials or alternate URLs.

## 6. Naming conventions

Names must be descriptive, consistent across layers, and unambiguous. Canonical status enum values are defined in [04 §3](../architecture/04-database-design.md); API error codes in [05 §6](../architecture/05-api-design.md).

### 6.1 General and Python

| Kind | Rule | Examples |
|---|---|---|
| Python package/module | `snake_case` | `scholarships`, `preferred_fields.py`, `public.py` |
| Python function/variable | `snake_case` | `verify_cycle`, `user_id`, `eligible_cycle_ids` |
| Python class | `PascalCase` | `ApplicationService`, `DocumentVersion` |
| Python exception | `PascalCase` ending in `Error` | `StaleVersionError`, `ConsentRequiredError` |
| Constant | `UPPER_SNAKE_CASE` | `MAX_UPLOAD_BYTES`, `APPROVAL_TTL_HOURS` |
| Type variable | `PascalCase` or `T`-prefix | `T`, `TModel` |
| API schemas | `PascalCase` with suffix | `LoginRequest`, `DocumentVersionResponse`, `WorkflowStatus` |
| Repositories/services/adapters | noun + role suffix | `ApplicationRepository`, `EligibilityService`, `SearchApiAdapter` |
| Handler/event functions | `handle_<event>` / `on_<event>` | `handle_document_version_added` |
| Private helpers | leading underscore | `_canonicalize_answers` |
| Test modules/functions | `test_*.py`, `test_<behavior>` | `test_approval_voided_on_document_replacement` |
| Queue names | lowercase snake (proposed exact names per 02 §6.2) | `research`, `verification`, `documents`, `assessment`, `ai`, `notifications`, `maintenance` |
| Agents/workflows | lowercase snake, matching domain names | `research`, `verification`, `application_draft`, `document_extraction` |

### 6.2 TypeScript, React, and extension

| Kind | Rule | Examples |
|---|---|---|
| React component | `PascalCase` (file and symbol) | `ApplicationReviewPanel.tsx` → `ApplicationReviewPanel` |
| Hook | `use` + `PascalCase`; file `useCamelCase.ts` | `useApplicationReview.ts` → `useApplicationReview` |
| Functions/variables | `camelCase` | `loadMatches`, `isSubmitting` |
| Types/interfaces/enums-like unions | `PascalCase` | `ApplicationVersion`, `BrowserCommandKind` |
| True constants | `UPPER_SNAKE_CASE` | `APPROVAL_TTL_HOURS` |
| Non-component modules | `kebab-case.ts` | `api-client.ts`, `format-deadline.ts` |
| Next.js route files | framework reserved names | `page.tsx`, `layout.tsx`, `loading.tsx`, `error.tsx`, `not-found.tsx`, `route.ts` |
| Route folders | `kebab-case` | `scholarships/`, `ai-activity/`, `preferred-fields/` |
| Chrome extension files | `kebab-case.ts` | `service-worker.ts`, `api-client.ts`, `inspector.ts`, `executor.ts`, `guards.ts` |
| Tests | `*.test.ts(x)`; Playwright `*.spec.ts` | `ApplicationReviewPanel.test.tsx`, `extension-fill.spec.ts` |
| Status/command constants | `UPPER_SNAKE_CASE` values as canonical strings | `SUBMISSION_UNCONFIRMED = 'submission_unconfirmed'` |
| Component symbols | `PascalCase`; avoid abbreviations | `BrowserConnectionStatus`, not `BrowConnStat` |

### 6.3 API, database, and events

| Kind | Rule | Examples |
|---|---|---|
| API paths | Plural nouns, `kebab-case`, under `/api/v1` | `/api/v1/preferred-fields`, `/api/v1/documents`, `/api/v1/workflows/discovery` |
| Query params/JSON fields | `snake_case` | `next_cursor`, `deadline_at`, `funding_status` |
| Error codes | lowercase `snake_case`, stable | `validation_error`, `stale_version`, `reauthentication_required`, `submission_unconfirmed` |
| Headers | Standard casing | `Idempotency-Key`, `If-Match`, `X-CSRF-Token`, `Retry-After` |
| Database tables | Plural `snake_case` | `application_versions`, `scholarship_claims`, `one_time_tokens` |
| Columns | Singular `snake_case` | `user_id`, `deadline_at`, `funding_status`, `created_at` |
| Foreign keys | `<entity>_id` referencing `<entity>s.id` | `application_id`, `cycle_id`, `document_version_id` |
| Primary keys | `id uuid PRIMARY KEY` | `id` |
| Timestamps | `*_at` in `timestamptz` | `created_at`, `verified_at`, `expires_at`, `deleted_at` |
| Boolean columns | `is_*` / `has_*` / past-participle | `is_current`, `email_verified_at` for timestamps |
| Enum-like values | lowercase `snake_case` codes; labels only in UI | `verified_fully_funded`, `ready_for_review`, `clean` |
| Constraints/indexes | Prefix by type + table/columns (Alembic naming convention) | `pk_applications`, `fk_application_versions_application_id`, `uq_application_approvals_live`, `ix_agent_tasks_status`, `ck_funding_amount_non_negative` |
| Events | `<entity>.<past_tense>` | `document.version_added`, `scholarship.cycle_verified`, `application.approval_voided` |

- Never use ambiguous abbreviations (`tmp`, `mgr`, `cnt`, `usr`) or encode types in names (`str_name`, `list_items`).
- Use `user_id` consistently for the owner of user-scoped records; do not invent synonyms (`owner`, `student`, `account_id`) in persistence/authorization code.
- Use exact names from the architecture (module names, table names, status values, agent roles, browser command kinds) rather than renaming them locally.

## 7. Folder and file naming conventions

### 7.1 Planned monorepo structure

The repository layout is defined in [09 — Project structure](../architecture/09-project-structure.md). Model 01 implements the backend, frontend, worker, infrastructure, and test foundations; extension, shared contracts, scripts, and CI workflows remain future work.

```text
scholarai/
├── README.md
├── .env.example                         # names + safe examples only (Phase 1B)
├── docker-compose.yml                   # Phase 1B
├── pyproject.toml                       # final placement decided in Phase 1B per 09
├── apps/
│   ├── api/
│   │   ├── src/scholar/
│   │   │   ├── main.py
│   │   │   ├── core/                    # config, logging, db session, security, outbox, errors
│   │   │   └── modules/<module>/        # 11 modules; see module layout below
│   │   ├── migrations/                  # Alembic env.py + versions/
│   │   └── tests/                       # optional API-level tests
│   ├── web/                             # Next.js app/, components/, features/, lib/, tests/
│   └── chrome-extension/                # background/, content/, popup/, shared/, tests/
├── workers/                             # celery_app.py, tasks/, schedules.py
├── packages/shared-contracts/           # openapi.json, commands/, generated/
├── infrastructure/                      # docker/, compose/, proxy/, deployment manifests
├── scripts/                             # seed.py, generate_contracts.*, backup.*, restore.*
├── tests/                               # integration/, e2e/, security/, fake_portal/, ai_cases/
├── docs/                                # architecture/, development/, adr/, runbooks/, design/, reference/
└── .github/workflows/                   # CI/CD pipelines
```

### 7.2 Backend module layout (repeated for all 11 modules)

```text
apps/api/src/scholar/modules/<module>/
├── __init__.py
├── public.py            # ONLY cross-module import surface
├── api/                 # router.py, schemas.py
├── application/         # services.py, handlers.py
├── domain/              # models.py, rules.py (pure; no I/O/framework imports)
├── infrastructure/      # models.py, repositories.py, adapters.py
└── tests/               # module unit tests
```

### 7.3 File and folder rules

- Directory and file names are lowercase; use `snake_case` for Python packages/modules, `kebab-case` for TypeScript/web/route folders and non-component TS files, `PascalCase.tsx` for React component files, and `UPPER_SNAKE_CASE` only for conventional root files (e.g., `README.md`, `LICENSE`, `Dockerfile`).
- All 11 modules use the exact directory name and layer structure above. No module-specific top-level folders, no parallel "services/" tree, no second backend package.
- `scholar/core/` contains only shared cross-cutting infrastructure (config, logging, DB session, security helpers, outbox, error types); **no business rules** and no imports from modules.
- No generic dumping grounds (`utils.py`, `helpers.py`, `misc.ts`, `common/`) unless their purpose/ownership is explicit and narrow. Prefer feature/module-local helpers.
- Tests live where [09 §7](../architecture/09-project-structure.md) places them: module unit tests beside modules; integration/security/e2e/AI cases/fake portal under root `tests/`; component tests under `apps/web/tests`; extension unit tests under `apps/chrome-extension/tests`.
- Fake portal and test data live under `tests/fake_portal/` and fixtures; never add fake portal routes to production apps or use real portal pages/credentials.
- Frontend folders: `apps/web/app/` for routes, `apps/web/components/` for shared UI, `apps/web/features/<domain>/` for domain UI/hooks, `apps/web/lib/` for API client/formatting; do not put API secrets or business rule owners in the web app.
- Extension folders: `background/` for service worker/polling, `content/` for inspect/executor/guards, `popup/` for pairing/status/revocation, `shared/` for generated command types and validation. Content scripts never import popup/background-only privileged modules.
- Docs: architecture files remain `NN-kebab-case.md`; accepted ADRs use `docs/adr/NNNN-kebab-case-title.md`; runbooks `docs/runbooks/<kebab-case>.md`; development guides `docs/development/<UPPER_SNAKE_CASE>.md`; reference material is immutable under `docs/reference/`.
- Generated files (`packages/shared-contracts/openapi.json`, `packages/shared-contracts/generated/**`, other generated artifacts) are never hand-edited; they are regenerated by scripts and checked for drift in CI.
- Scripts are numbered/prefixed by verb only when order matters; otherwise descriptive `kebab-case`/`snake_case` names (e.g., `seed.py`, `generate_contracts.py`, `backup.py`). No one-off scratch files committed.
- Every new file/folder must belong to a planned area in [09](../architecture/09-project-structure.md). If a new top-level area is genuinely needed, update 09 and get approval in the same PR.

## 8. Documentation standards

- **Sources of truth:** the architecture docs under `docs/architecture/` and the reference PDF define architecture; accepted ADRs in `docs/adr/` record decisions and supersede earlier decisions. Code and docs must not contradict each other.
- **Update in the same PR:** any change to module boundaries, schema, statuses/enums, API endpoints/contracts, agents/prompts/tools, security controls, env vars, deployment, or tests updates the affected docs, `.env.example`, OpenAPI/TS contracts, and diagrams in the same PR. Do not leave documentation drift for later.
- **No silent rewrites of architecture:** do not edit the PDF; do not rewrite accepted decisions. Record hard-to-reverse or changed decisions as a new ADR (`docs/adr/NNNN-title.md`) with status, context, decision, alternatives, consequences, and link it from the relevant architecture doc. Supersede older ADRs explicitly.
- **Requirement traceability:** where practical, PRs and module docs cite requirement IDs (`FR-*`), architecture section/doc, or ADR. Distinguish **PDF baseline**, **Proposed**, and **Approved** items honestly.
- **Honest evidence:** never claim a check/test/result was run unless it was actually run. Record skipped/waived checks with reason and approver. Never include fabricated screenshots, command output, metrics, or test results. No real student data or secrets in docs; redact logs/screenshots.
- **Markdown style:** one H1 per document; ATX headings; fenced code blocks with language tags; tables for structured rules; relative links with URL-encoded spaces; no broken links/anchors; finish files with a newline; keep lines readable (tables/code exempt).
- **Mermaid diagrams:** update affected diagrams in the same PR; keep node IDs unique and syntax valid for the configured Mermaid version; validate every Mermaid block before merging (CI or local `mmdc` validation). No secret/hostile text in diagrams; diagrams are documentation, not runtime config.
- **Module documentation:** each module gets a short `README.md` (when implementation starts) covering responsibility/ownership, owned tables, public interface (`public.py`), events consumed/emitted, configuration/env vars, permissions/security notes, and how to run its tests.
- **Runbooks:** operational changes add/update runbooks under `docs/runbooks/` for deploy/rollback, restore, incident response, token/session revocation, secret rotation, and account deletion/export (as applicable).
- **API/contract docs:** OpenAPI is generated from FastAPI and committed; generated TypeScript types are committed; error/status reference tables in architecture docs are updated when enums change. Hand-written duplicate contracts are prohibited.
- **PR descriptions count as documentation:** use the structure in §15; include actual tests run and acceptance criteria. For UI changes, include screenshots at phone and desktop sizes and accessibility notes.
- **Dependency/tooling documentation:** new tools or commands are documented in README/this file/CI configuration so a fresh clone can run them.
- **Doc review:** docs changes follow the same PR/review flow; at least one reviewer checks technical accuracy and link/diagram validity before merge.

## 9. Error-handling standards

### 9.1 Principles

- Validate at every trust boundary (HTTP requests, uploads, web/extension messages, extension DOM data, external pages/files, provider responses, env config). Fail closed, never open.
- Errors are typed, actionable, and safe to expose. Internal details (stack traces, SQL, file paths, provider responses, secrets, prompts, document text) never reach clients/logs unfiltered.
- Never swallow exceptions or catch broad exceptions without bounded handling and logging. Preserve the cause via exception chaining; use domain-specific exception types and stable error codes.
- External side effects are made idempotent/resumable: persist step outputs/state before continuing; use idempotency keys; bounded retries with backoff/jitter; no auto-retry on submit.
- Unclear external outcomes map to explicit fail-safe states: `Funding Needs Verification`, `unknown`, `Submission Unconfirmed`, `pending_review`, `manual` portal mode, or `skipped_no_consent` — never silently success/verified.

### 9.2 API errors

- All API errors use RFC 7807/9457 problem details with `Content-Type: application/problem+json`: `type`, `title`, `status`, `detail`, `instance`, plus stable `code` and optional `errors[]` (field/code/message). No HTML error pages or raw FastAPI default validation payloads for API clients.
- Status mapping baseline (canonical codes in [05 §6](../architecture/05-api-design.md)):

| Status | Use | Examples |
|---|---|---|
| `400` | Malformed request/syntax where applicable | Malformed JSON/parameters |
| `401` | Not authenticated / invalid credentials / revoked or expired token | `not_authenticated`, `invalid_credentials`, `invalid_or_revoked_token` |
| `403` | Authenticated but forbidden by policy / CSRF / re-auth required | `csrf_failed`, `reauthentication_required`, `origin_not_allowed` |
| `404` | Resource not found **or belongs to another user** (no existence leak) | Cross-user document/application/workflow |
| `409` | State conflict / stale version / duplicate / approval conflict | `stale_version`, `duplicate_or_out_of_order`, `approval_exists` |
| `413` | Upload exceeds size limit | `file_too_large` |
| `415` | Unsupported media type | `unsupported_file_type` |
| `422` | Schema/validation/business validation failure | `validation_error`, `unknown_filter` |
| `429` | Rate limit or LLM budget exhausted; include `Retry-After` where applicable | `rate_limited`, `budget_exceeded` |
| `202` | Async job accepted (not an error) | Upload/workflow/verification triggers |

- **Rate-limit and validation failures are not exceptions to visibility:** return correct codes safely; never reveal whether another account exists (auth/reset flows use generic responses).
- Fresh sign-in required → `403` with `code: reauthentication_required`; never silently downgrade or perform sensitive action.
- Upload validation rejects before full buffering where possible; file type checks use magic bytes, not extension/header alone.
- Error messages help the student know *what happened, why, and how to fix it* without exposing internals; use text labels and accessibility-friendly messages in UI.

### 9.3 Backend, workers, and AI agents

- Domain/application exceptions are mapped once at the API boundary; routers do not construct raw HTTP errors scattered across code. Unexpected exceptions are captured by Sentry (PII scrubbed) and return generic `500` problem details with an incident/correlation ID — never a stack trace.
- Authorization errors for user-owned resources return `404` to avoid enumeration; admin endpoints use explicit role checks and audit.
- Transactions roll back on error; partial writes never leak. Outbox events roll back with the failed transaction; committed events are retried idempotently by dispatcher. External calls happen outside DB transactions.
- Celery tasks: parse envelope → idempotency check → call service → persist result. Retry only transient network/provider errors with exponential backoff + jitter and a max-attempt cap; permanent/policy/validation/auth errors fail fast. Record `attempt`, error class/message (redacted), and route poison/final failures to failed-job list/review. Lease expiry sweeper requeues stale running tasks safely. **Submit tasks are never retried.**
- Agent steps use the shared envelope `{workflow_id, task_id, user_id, input, schema_version}` → `{status, output, evidence, errors}`. Validate with strict Pydantic schemas; invalid schema/evidence is retried at most **twice**, then routed to human review — never coerced into success. Quote-not-found (verification) rejects the claim; conflict routes to admin review; budget exhaustion pauses with `budget_exceeded`; no agent can approve/consume approval/set declarations/submit.
- Safe-fetch failures (non-HTTPS, private IP, redirect to disallowed target, oversized/slow response, unsupported content type) fail closed and are logged with source hash/URL metadata, never with response body secrets. Extension rules (§2.3) fail closed on origin mismatch/changed layout/low confidence.

### 9.4 Frontend and Chrome extension errors

- Parse problem details by stable `code`; show user-friendly, accessible error messages with recovery actions; never display raw JSON/HTML/stack traces. Preserve form input when retry is safe; for submit failures never offer automatic retry — show **Submission Unconfirmed** state and guidance.
- Map `409 stale_version` to reload/review flow; map `403 reauthentication_required` to fresh sign-in prompt; map `429` to `Retry-After` guidance; offline/network failures show retry affordance without duplicating side effects.
- Use route `error.tsx` and error boundaries for unexpected render failures; log client errors without PII/tokens; do not send raw DOM/page content to logs.
- Extension errors are bounded to the active command: on low confidence/changed layout, stop, highlight field, notify student; on origin mismatch, abort command; on revoked/expired token, stop polling and show disconnected state; on lost submit response, show **Submission Unconfirmed** and never click again automatically.
- Every form/action disables duplicate submission while in flight, handles timeout/cancellation, and treats server response as authoritative.

### 9.5 Error testing

- Tests cover each new error path: validation, unauthorized/cross-user `404`, forbidden/re-auth/CSRF, conflict/duplicate, rate/budget, file rejection (`413`/`415`/`422`), external provider failure, timeout/retry exhaustion, invalid agent output ×2 → review, and fail-safe states. Tests must assert no side effects (no duplicate rows/commands/submissions) on error.

## 10. Logging standards

### 10.1 Format and required fields

- Use structured **JSON logs** in the backend/workers (standard logging with a JSON formatter), never `print` or ad-hoc string logs. One event per line.
- Each log event includes: UTC ISO-8601 timestamp, level, service/process role (`api`, `worker`, `scheduler`), component/module, event/action, outcome/status, `request_id`/`correlation_id`, `trace_id`/`span_id` when tracing is enabled, and latency for request/job events. Include `user_id` only when needed (pseudonymous/keyed where appropriate); include `workflow_id`, `task_id`, `attempt` for jobs; include `tokens`/`cost`/`model`/`schema_version` for LLM calls (never prompt contents).
- Propagate correlation/request IDs from API → outbox → task → agent step using OpenTelemetry spans/context; Sentry captures exceptions with `before_send` PII scrubbing.
- Use levels consistently: `DEBUG` (development diagnostics, off by default in production), `INFO` (significant lifecycle/business events with minimal metadata), `WARNING` (degraded/recoverable/retrying), `ERROR` (failed operation needing attention), `CRITICAL` (security/data-loss incidents). Do not log routine high-frequency polling at INFO; avoid log spam.
- Logs are UTF-8 JSON lines with safe serialization; avoid huge payloads, maps, or loops of logs per item (log counts/IDs instead).

### 10.2 Never log

Never log or print, in any environment:

- Passwords, password hashes, session IDs/tokens, CSRF tokens, extension/pairing tokens, email-verification/reset tokens, authorization/cookie headers, API keys, encryption keys, or secrets.
- Full uploaded document contents, OCR text, extracted personal facts, raw LLM prompts containing personal data, model responses containing personal data, or raw provider payloads.
- Portal credentials, cookies, history, page secrets, or full external page bodies.
- Payment data (no payments in v1), full request bodies of auth endpoints, or sensitive metadata not needed for debugging.
- Another user's data or cross-user identifiers in logs/traces.

If diagnostic data beyond redacted metadata is needed during development, use synthetic fixtures only and never real student data.

### 10.3 Audit and agent logs

- The append-only `audit_logs` table records security- and approval-relevant actions (actor, action, entity, metadata, timestamp, request/correlation ID) via the audit module/public events; it is separate from debug logs, contains no secrets/document contents, and the application DB role cannot UPDATE/DELETE it. On account deletion, personal identifiers are removed/de-identified while preserving audit integrity.
- `agent_logs` are append-only, redacted, structured per attempt (level, event, validation/error summary, tokens, cost); no raw document/page text, prompts with PII, or secrets. Admin/AI-activity endpoints expose metadata/status/cost, not raw private prompts or document text.
- Log retention and access follow least privilege and [07 §10.2](../architecture/07-security-and-privacy.md) (proposed defaults; update runbooks when final values approved).

### 10.4 Client and extension logging

- Web and extension production code must not log tokens, PII, or raw API payloads to console or remote trackers; avoid noisy console output. Client error reporting (if added/approved) must scrub PII/URLs/secrets and never include document contents.
- Extension background/content scripts log only minimal command IDs/status at debug level in dev builds; never log portal page values or tokens.

### 10.5 Logging verification

- Add/keep tests that assert redaction of known sensitive fields, correlation ID propagation, and absence of secret/document content in captured logs. Review logging changes in the PR checklist (§16).

## 11. Environment-variable standards

### 11.1 Rules

- **All runtime configuration comes from environment variables** validated at application startup through a single typed settings/config module (planned `scholar/core/config.py` for the API/workers; web build/runtime config via Next.js env conventions). Do not scatter `os.getenv`/`process.env` reads through business logic; inject settings.
- Config validation **fails fast** with a clear, secret-free error message if required values are missing, malformed, or if a production safety gate is missing. Production must not silently fall back to dev defaults or insecure values.
- Variables use `UPPER_SNAKE_CASE`; names are explicit and namespaced where appropriate; boolean values are explicit `true`/`false`; durations include units or are documented (e.g., seconds/minutes) and parsed/validated into typed values.
- Only documented variables may be read. Every new/renamed/removed variable updates: config schema, `.env.example`, this doc (if naming/lifecycle rule changes), `docs/architecture/08-deployment-architecture.md` §1.1, Compose/CI/deployment config, and tests in the same PR.
- `.env.example` is committed with variable **names**, comments, and safe synthetic/example values only. Real `.env` files (`.env`, `.env.local`, `.env.*.local`, etc.) are git-ignored and must never be committed. Do not commit real secrets anywhere in history.
- Production secrets come from the platform secret manager or encrypted secret storage — never plain `.env` files in the repository, container images, CI logs, or client bundles.
- In v1, owner/user-supplied LLM and search API keys are stored per A4 securely, never logged or returned in API responses, and can be rotated/revoked. `NEXT_PUBLIC_*` may contain only non-secret origins/flags; never put keys/tokens in public env vars or extension bundles.
- Tests use synthetic config/fakes and never real credentials; integration tests use ephemeral service credentials; local development uses clearly labelled dev-only credentials and synthetic data.

### 11.2 Configuration surface (proposed names from architecture 08 §1.1)

| Group | Baseline variables (exact names finalized in Phase 1B/08 §1.1) | Notes |
|---|---|---|
| Runtime | `SCHOLAR_ENV`, `SCHOLAR_LOG_LEVEL`, `SCHOLAR_BASE_URL`, `SCHOLAR_WEB_ORIGIN` | Validated enum for environment; strict CORS/Origin allowlist; base URL for links. |
| Frontend (public) | `NEXT_PUBLIC_API_BASE_URL` | Non-secret API origin embedded in the browser bundle; web app appends `/api/v1`. Never place secrets in `NEXT_PUBLIC_*`. |
| Database/Redis | `DATABASE_URL` (migration/owner role), `DATABASE_APP_ROLE_URL` (RLS app role), `REDIS_URL` | App role subject to RLS and no `BYPASSRLS`; migrations use separate role; Redis ephemeral. |
| Storage | `OBJECT_STORAGE_ENDPOINT`, bucket names, region, credentials reference | Local folder adapter in dev; S3-compatible private storage in production. |
| Auth/session | `SESSION_PEPPER`, `CSRF_SECRET`, `SESSION_IDLE_TTL` | Secrets from secret manager; session/token TTLs validated (proposed values in 07). |
| Extension | `EXTENSION_TOKEN_TTL` | Pairing code TTL is fixed 5 minutes; token lifetime open (O-09). |
| LLM/search | `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`, `SEARCH_API_KEY`, per-user/per-day budget settings | Owner-supplied keys (A4); keys never logged/returned in API responses. |
| Email | Provider, from address, credentials reference | Provider/domain open (O-04). |
| Observability | `OTEL_EXPORTER_OTLP_ENDPOINT`, `SENTRY_DSN`, `SENTRY_ENVIRONMENT` | PII scrubbing enforced. |
| Limits | Upload max bytes, fetch size/time/redirect limits, queue concurrency, rate limits | Defaults per docs 05/07; validate ranges at startup. |

- `SCHOLAR_ENV` must clearly distinguish local/CI/staging/production (final enum spelling fixed in Phase 1B config and documented in 08); behavior differences (debug logging, secure cookies, fake providers, egress allowlist) are explicit and validated — never inferred from hostname alone.
- Never log env values wholesale; settings representations must mask every secret field.

## 12. Testing standards

### 12.1 Principles

- **TDD where practical:** write a failing test for new behavior/bug first, then implement the smallest fix, then refactor. Every bug fix gets a regression test that failed before the fix.
- Tests are deterministic, isolated, fast by default, and independent of execution order. No `sleep`-based synchronization; inject clocks for time-dependent logic; freeze time where appropriate.
- No test may contact a real scholarship portal, use real student data/credentials, or make paid/unmocked LLM/search/email calls in default CI. Use the fake portal, fixed fixtures, fake providers, and recorded LLM replies. Paid live LLM tests are separate, explicit opt-in only, cost-logged, never required for CI green.
- **No test result is reported unless it was actually executed.** Never claim green tests/checks you did not run; mark skipped/waived tests honestly with reason and approver.
- Tests assert behavior and safety invariants, not implementation details. Use factories/fixtures for readable setup; mock only external boundaries, never the security rules being verified (e.g., never mock away RLS or approval checks).
- Coverage is a floor, not a goal: baseline target is **≥80% line coverage for new/changed unit-testable code** (domain/application services, feature logic) and **100% behavior coverage of required safety paths**. Do not write assertion-free tests to raise a number.

### 12.2 Test levels and required coverage

Per [10 §5](../architecture/10-development-roadmap.md) and [09 §7](../architecture/09-project-structure.md):

| Level | Scope | Tooling | Where |
|---|---|---|---|
| **Unit** | Pure domain rules, hashing, deadline/timezone logic, state transitions, schema validation, React component logic | pytest; Vitest + React Testing Library | Module `tests/`, `apps/web/tests`, `apps/chrome-extension/tests` |
| **Integration** | Repositories against real PostgreSQL + Redis; constraints, composite ownership keys, RLS, outbox, migrations, job retries/leases | pytest + real service containers | `tests/integration/` |
| **API / contract** | Request/response schemas, authorization, error shapes, CSRF, rate limits, optimistic concurrency, generated types/OpenAPI drift | pytest + FastAPI HTTP layer + contract generator/check | `apps/api/tests/`, `tests/` |
| **AI workflows** | Fixed workflow cases with recorded LLM replies; invalid output ×2 → review; quote-not-on-page rejection; conflicts; budget exhaustion; injection resistance; killed job resume | pytest with fake LLM adapter | `tests/ai_cases/` (live paid run separate) |
| **Extension / E2E** | Real web + extension against fake portal: pairing, fill, upload, CAPTCHA/OTP pause, changed layout, lost response, browser restart; web journeys on phone/desktop + accessibility | Playwright, Vitest/RTL, axe (when wired) | `tests/fake_portal/`, `tests/e2e/` |
| **Security** | Two-user isolation across every owned endpoint/resource, auth/session/CSRF/rate limits, upload/malware/parser, SSRF, approval replay/expiry/void/readback, token theft/revocation/origin abuse, admin restrictions, log/secret redaction, prompt injection | pytest security suite + scanners | `tests/security/` |

### 12.3 Required tests per change type

- **Bug fix:** regression test reproducing the bug first.
- **New/changed endpoint:** success path, validation errors, authn/authz (including cross-user `404`), CSRF/Origin for cookie flows, rate limit, problem-details shape/codes, audit event where relevant.
- **New/changed table/constraint/migration:** migration test from empty DB and previous release; RLS policy test under app role; composite ownership FK test; partial unique/immutability/append-only constraint tests; two-user isolation.
- **New UI/component:** behavior and keyboard/accessible-name tests; loading/empty/error states; status text labels; responsive/e2e where journey changes.
- **New extension command/guard:** unit tests for origin guard, low-confidence stop, pause cases, message validation, token isolation; e2e against fake portal where flow changes.
- **New/changed agent step:** schema-valid/invalid output tests, retry max 2 → human review, evidence/quote validation, consent gate, tool permission boundaries, no approve/submit calls, budget/timeout behavior; recorded provider replies.
- **Security boundary or new external input:** add/update threat-model notes and security corpus cases (SSRF, upload, injection, isolation, etc.).
- **Always-tested safety invariants (§2.4):** every relevant phase/PR verifies them with tests and evidence; no phase may regress an earlier invariant.

### 12.4 Test data and fixtures

- Use synthetic students (at least user A and user B for isolation tests), grade scales (including incompatible scales), language test expiry dates, document fixtures (valid PDF/PNG/JPEG + malicious/malformed samples), official-page snapshots, recorded LLM responses, and fake portal pages (normal, upload, CAPTCHA pause, changed layout, lost response, JS public page).
- Fixtures live in the repository test paths; never commit real documents, real personal data, portal credentials, or production secrets. The seed script creates taxonomy/roles/demo synthetic data only.
- Tests for async jobs use the real broker/worker path where integration-level behavior matters or a deterministic eager mode where appropriate; never rely on wall-clock sleeps.

### 12.5 Execution and CI gates

Phase 1B wires package scripts/workflows; the required gates on every PR are:

- Python: format check, lint, type check (`mypy`), unit tests, integration tests with PostgreSQL + Redis, API/contract tests, `import-linter` boundary check, migration check (empty DB and previous release as configured), dependency vulnerability scan, secret scan.
- Web/extension: format/lint, TypeScript type check, unit/component tests, build; contract/generated-types drift check; extension manifest/permission/CSP checks.
- Heavier suites: fake-portal E2E, full security suite, accessibility audit, and AI recorded cases run per PR/nightly/phase gate as configured in [10 §6](../architecture/10-development-roadmap.md); all must be green at phase gates.
- **Phase gates:** do not start the next phase until the current phase's checks pass **and all earlier phase tests still pass**, the demo is shown, and explicit owner go-ahead is received. Passing CI alone is not permission to proceed.

## 13. GitHub issue and branch workflow

### 13.1 Issue management

- Inspect existing GitHub Issues before creating new ones.
- For each development model, create up to **7** meaningful, independently actionable Issues when the scope supports them. Every Issue has a title, description, objectives, acceptance criteria, and relevant labels. Do not create duplicate, artificial, trivial, or unrelated Issues.
- Solve up to **4** Issues per development cycle, prioritizing dependencies and importance. Keep remaining valid Issues open for later development.
- Update Issues with actual progress, the associated PR, and implementation details. Close an Issue only when every acceptance criterion is satisfied and its changes are merged into the appropriate integration branch — never merely because code or documentation was written.
- Do not claim an Issue is solved before its changes are merged into the appropriate integration branch, and do not close unresolved Issues.

### 13.2 Branch naming and creation

- `main` is the production-ready branch. `develop` is the overall integration branch. Each model uses an assigned integration branch named `model/<NN>-<scope>` created from `develop` (for example, `model/01-foundation`).
- Never develop directly on `main` or `develop`. Do not commit or push directly to a `model/*` integration branch either; every change goes through a short-lived feature branch and a pull request, except an explicitly owner-approved emergency documented in the PR/commit. Never force-push, reset, or overwrite shared branches.
- Create multiple focused feature branches when work can be separated safely; do not create unnecessary branches. Before starting work, synchronize the relevant model branch with the latest `develop` when appropriate through an owner-approved/reviewed update, then create feature branches from the latest relevant model branch.
- Name feature branches `feature/<model-number>-<short-description>` (lowercase ASCII, digits, and hyphens; for example, `feature/01-development-standards`). Other branch types use `<type>/<scope>-<short-kebab-summary>`:

| Type | Use | Example |
|---|---|---|
| `feature/` | Model feature or foundation work | `feature/01-development-standards` |
| `fix/` | Bug fix | `fix/01-approval-void-on-document-replace` |
| `docs/` | Documentation-only change | `docs/update-api-error-codes` |
| `refactor/` | Behavior-preserving restructure | `refactor/extract-outbox-helper` |
| `test/` | Test-only change | `test/two-user-isolation-documents` |
| `chore/` | Tooling/maintenance/dependencies | `chore/ci-add-import-linter` |
| `security/` | Security hardening fix/control | `security/harden-upload-scan` |
| `hotfix/` | Urgent production fix from `main` (still via PR) | `hotfix/session-cookie-expiry` |

- The name should identify the model/phase/module/work item clearly. One branch = one logical change/PR; split large work into focused branches rather than one long-lived branch. Never force-push or overwrite existing work.
- Do not reuse branches after merge; delete the remote/local feature branch after it merges into its integration branch. Do not delete `model/*`, `develop`, or `main` shared branches. Rebase onto the integration branch or merge the integration branch into your feature branch to stay current; never force-push a branch under active review without a comment explaining why.
- Promotion from a model integration branch to `develop`, and from `develop` to `main`, happens only through reviewed and owner-approved pull requests. Never rewrite shared branch history.

## 14. Commit message conventions

Use **Conventional Commits**:

```text
<type>(<scope>): <imperative summary>

[optional body explaining what and why, wrapped at 72 chars]

[optional footer: Refs: ... / BREAKING CHANGE: ...]
```

- **Types:** `feat`, `fix`, `security`, `docs`, `test`, `refactor`, `perf`, `chore`, `build`, `ci`, `style`, `revert`. Use `security` for security improvements, `fix` for security bug fixes, and `chore`/`ci` for security tooling; do not invent ad-hoc types.
- **Scope:** module/area/topic, e.g. `api`, `web`, `extension`, `workers`, `database`, `security`, `docs`, `foundation`, `auth`, `profiles`, `documents`, `scholarships`, `assessment`, `applications`, `browser`, `notifications`, `ai`, `audit`, `admin`.
- **Summary:** imperative mood, lowercase start, no trailing period, concise (target ≤72 characters total); describes the change, not file names or "update stuff".
- **Body:** explain what changed and, more importantly, **why** (constraints, requirement ID/architecture reference, tradeoffs, migration/compat notes). Wrap lines ~72 characters.
- **Footers:** reference phase/issue/ADR (`Refs: #12`, `Refs: docs/adr/0004-...md`) and declare breaking changes with `BREAKING CHANGE: ...`. Do not put secrets/PII in commit messages.
- **Commit granularity:** use multiple meaningful commits throughout development; one logical change per commit; commits build/pass tests where practical; no empty commits, artificial activity-inflating commits, WIP/fixup/merge-noise commits in final PR history (squash/reword before review as needed); do not include generated junk, local env files, or unrelated formatting churn.
- **Examples:**
  - `docs(foundation): add development standards`
  - `feat(auth): rotate sessions on password change`
  - `fix(applications): void approvals on document replacement`
  - `security(uploads): enforce magic-byte validation`
  - `test(extension): cover changed-layout pause on fake portal`
  - `refactor(ai): extract provider adapter interface`
- Releases/merges use repository-defined merge strategy (default: squash merge feature PRs with the PR title as the conventional commit; preserve safety/audit history where required). Never rewrite `main`, `develop`, or model integration branches.

## 15. Pull request standards

Every PR stays scoped, targets its applicable integration branch (`model/<NN>-<scope>` while that model is active; otherwise `develop`; or as explicitly directed by the repository owner), and must be reviewable without guessing. Do not open feature PRs against `main` or `develop` while the change belongs to an active model branch. Create multiple focused PRs when work can be reviewed and merged independently; do not combine unrelated work in one PR.

### 15.1 Before opening

- Branch is based on and up to date with its integration branch; all required checks pass locally and in CI; diff is reviewed by the author; no secrets, unrelated files, debug code, or formatting churn; docs/contracts/env examples updated; PR is not marked ready until CI green (draft PR allowed for early feedback).
- Keep PRs small and focused: one logical change; target ≤400 changed lines excluding generated/lock/doc-only files where practical. Split or explain larger PRs. Do not mix refactoring with behavior changes unless unavoidable and called out.

### 15.2 Required PR description

Use these sections (a repository PR template will be added in Phase 1B; until then include them in the body):

1. **Summary** — what/why, phase/work item, link to the relevant Issue (`Refs #N`/`Closes #N`), and links to requirement/architecture/ADR; note proposed/approved status if architecture-affecting.
2. **Changes** — grouped file/module list, explicitly list every modified file, and key decisions; call out schema/migration, API/contract, env/config, security, and docs changes.
3. **Tests** — exact commands/scenarios executed and actual results; include screenshots/recording for meaningful UI changes and accessibility notes; list any skipped/unrun checks with reason and approver. Never claim tests you did not run.
4. **Acceptance criteria** — checkable criteria mapped to this change/phase; status per criterion.
5. **Architecture/contract/security impact** — boundary/module/schema/security impact; confirm no microservices/no violations; migrations expand/contract and rollback plan; threat-model updates if trust boundary changed; secrets/env changes.
6. **Limitations and remaining work** — known limitations, deferred work, limitations of current validation, and follow-up tasks, or state "None".
7. **Rollback/deployment notes** — migration order, feature flags/config, data considerations if applicable.
8. **Checklist** — author confirms docs, `.env.example`, contracts, tests, logging/redaction, accessibility, and security review completed.

### 15.3 PR title and workflow rules

- PR title uses Conventional Commit format and becomes the squash commit message (e.g., `docs(foundation): add development standards`).
- Fill the required description sections, link the relevant Issue, and mark the PR as draft while incomplete.
- After each PR, review the complete diff and run relevant tests, linting, type checks, security checks, and builds; fix failures rather than skipping or weakening checks.
- Required CI and human review must be green/complete before merge; address review comments or explain with reasoning; label blocking vs non-blocking comments. Human review is mandatory for security-sensitive changes: authentication, authorization, document access, AI permissions, browser automation, and scholarship application submission safeguards.
- **Do not approve or merge your own PR.** Never bypass branch protection and never merge failing or unreviewed changes. Merge automatically only when all required checks and repository-required approvals are satisfied; auto-merge never substitutes for required review or checks. If permissions or required approvals prevent merging, report the blocker.
- After merge, delete only the short-lived feature branch and verify the integration branch is green; update Issue progress, phase tracking, roadmap, and demo evidence as applicable. Never delete `model/*`, `develop`, or `main`.

### 15.4 Model integration

When all intended work for a model is complete:

1. Verify all feature PRs for the model have been merged into its `model/<NN>-<scope>` branch.
2. Run the complete model-level validation suite.
3. Create one integration PR from the model branch into `develop`, including a summary of all completed Issues and feature PRs.
4. Merge only after required checks and approvals; verify `develop` contains the expected changes.
5. Keep `main` untouched until the release process.

## 16. Code review checklist

Reviewers use this checklist; authors should self-review against it before requesting review. Check every applicable item and explain non-applicable items as needed.

### 16.1 Architecture and scope

- [ ] Change stays within the current phase/PR scope; no unrequested features or unrelated rewrites.
- [ ] Architecture remains Modular Monolith + Separate Workers + Independent Chrome Extension; **no microservices**, no RAG/vector DB, no new service/database split.
- [ ] Cross-module imports only via `public.py` or events; module layers respected (`domain` pure, `api` no repos/ORM); one module owns each table; allowed dependency direction preserved; `import-linter` updated/passing if new public APIs/events were added.
- [ ] Worker tasks are thin, idempotent adapters; state + outbox written atomically; Beat remains single; submit not retried.
- [ ] Extension changes respect MV3 permission list, typed commands, origin binding, no LLM/remote code, human-in-the-loop pauses, token isolation, submit grant/readback/no-retry.

### 16.2 Correctness and safety

- [ ] Requirement IDs/business rules are satisfied; deterministic eligibility/matching rules preserved; unknown never becomes pass; AI suggestions never mutate preferences.
- [ ] Funding/scope rules respected (Master's-only, fully-funded-only primary results, Needs Verification labels, A1 evidence required for verified fully funded, no guessed grade scales/timezones/deadlines).
- [ ] Documents remain optional; upload/scan/OCR/consent gates enforced; `skipped_no_consent` path works.
- [ ] Approval invariants untouched: immutable version hash covers answers/document checksums/declarations/destination; single-use; one live approval per version; 24 h expiry; fresh sign-in; personally ticked declarations; material change/readback mismatch voids approval.
- [ ] Submission safety: submit grant only for live matching approval; extension clicks once; unclear/absent result is `Submission Unconfirmed`; no auto-retry.
- [ ] AI: shared envelope/schema validation; max 2 invalid retries then human review; reading/extraction has no side-effect tools; no agent can approve/consume approval/declare/submit; prompt-injection treated as untrusted data; budgets/timeouts enforced.
- [ ] Money/time/concurrency/idempotency handled correctly (numeric money, UTC/timestamptz + source tz, optimistic locking/409, unique/partial constraints, no external I/O inside transactions).

### 16.3 Security and privacy

- [ ] Every new/changed endpoint/action authenticates and authorizes; user-scoped repositories/RLS/composite ownership keys enforced; cross-user returns `404` without existence leak; admin cannot open documents by default.
- [ ] Cookie sessions + CSRF + strict Origin checks for web state-changing requests; extension bearer token accepted only on `/api/v1/browser/*`; fresh re-auth for sensitive actions; rate limits applied.
- [ ] Input validated at boundary; output encoded; no SQL injection/XSS/SSRF/XXE/path traversal/unsafe deserialization; upload allow-list/magic bytes/size/malware scan/isolated parsing; signed short-lived download URLs.
- [ ] Safe-fetch rules implemented for any new fetch target (HTTPS only, block private/metadata/link-local IPs, re-check redirects, size/time/redirect limits, no credentials/cookies, no Playwright for portals).
- [ ] Secrets/config: no secrets in code/logs/commit/PR; env vars validated; `.env.example` updated; production secrets via secret manager; client bundles contain no secrets.
- [ ] Logging/Sentry/traces redact secrets, tokens, document contents, raw prompts with PII, portal page data; audit events added for security/approval-relevant actions; privacy/retention/consent rules followed.
- [ ] Threat model/security docs updated if a new external integration, upload type, portal policy, admin capability, or agent tool is introduced.

### 16.4 Data and migrations

- [ ] Ownership class correct (`user_id NOT NULL` + RLS for owned tables; shared catalogue no PII); composite ownership FKs; UUID PK; `timestamptz`; numeric money; canonical snake_case enum values.
- [ ] Constraints/indexes support invariants and query patterns; immutability/append-only triggers/permissions preserved (`application_versions`, `audit_logs`, `agent_logs`, approval consumption).
- [ ] Alembic migration is linear, reviewed, expand→contract, safe for previous release, tested on empty and previous DB; RLS/policies included; rollback/restore notes included; no destructive unapproved data change.

### 16.5 Errors, logging, observability

- [ ] Errors use typed exceptions/stable problem-details codes; status codes correct (`404` cross-user, `409` stale/duplicate, `422`, `429` + Retry-After, `413/415` uploads); no stack traces/internal details to clients; fail-safe states used.
- [ ] Retries bounded/backoff/jitter; submit never retried; failed jobs recorded/triaged; no swallowed exceptions.
- [ ] Structured JSON logs with correlation/trace IDs and minimal context; no secrets/PII/document content; appropriate levels; tests verify redaction where relevant; metrics/alerts added for new failure modes where applicable.

### 16.6 Frontend and extension

- [ ] Uses generated API types/contracts; no hand-written duplicate DTOs/enums; server remains authoritative for rules/statuses; no direct DB/storage/provider calls.
- [ ] Accessible UI: semantic elements, labels, keyboard/focus, ≥44 px targets, contrast ≥4.5:1, status text labels (not colour-only), loading/empty/error states, responsive phone/desktop; no broken layouts or unlabelled icon buttons.
- [ ] Sessions handled via HttpOnly cookie + CSRF; no tokens in localStorage/sessionStorage; no secrets in client bundles; `'use client'` only where needed.
- [ ] Extension: manifest/permissions minimal, origin guard, typed runtime validation, pause cases, low-confidence stop, token storage/isolation, no eval/remote code, submit rules, CSP maintained.

### 16.7 Tests and documentation

- [ ] New behavior has tests written first where practical; bug fix has regression test; tests cover success, error, authorization/isolation, edge cases, and required safety invariants.
- [ ] Integration tests use real PostgreSQL/Redis for RLS/constraints/outbox; unit tests are deterministic (time frozen/injected, no sleeps); no real portals/credentials/paid live calls in default CI.
- [ ] Test coverage meets baseline/floor; no assertion-free tests; skipped tests justified/approved; actual test commands/results included in PR and reproducible.
- [ ] Docs/contracts updated in same PR: OpenAPI + generated types + drift check, `.env.example`, architecture docs/ADRs, module README, runbooks, Mermaid validation, links/anchors valid.
- [ ] PR description complete (Summary, Changes, Tests, Acceptance criteria), commits conventional/clean, no unrelated files, no secrets, no generated junk.

### 16.8 Review disposition

- Reviewers mark comments **Blocking** (must fix before merge) or **Non-blocking** (suggestion/follow-up). Authors resolve or respond with rationale; re-request review after changes. Approval requires no unresolved blocking comments and green required checks.

## 17. Security requirements

All items in [07 — Security and privacy](../architecture/07-security-and-privacy.md) are mandatory. The following is the minimum contributor baseline; **Proposed** values remain proposals until approved.

### 17.1 Authentication, sessions, authorization

- Passwords: **Argon2id** with calibrated parameters, unique salt, rehash on parameter change; minimum length proposed 12 (max 128), check against breached/common lists without exposing the password; generic auth errors.
- Email uniqueness case-insensitive; email verification and password reset use single-use, time-limited hashed tokens in `one_time_tokens` (proposed 24 h / 30 min); login blocked until verified; reset revokes other sessions; responses don't reveal account existence.
- Login throttling: **5/min** (PDF) plus progressive delays/lockout; optional TOTP only, never silently required; rate-limit client-supplied IP headers ignored unless trusted proxy.
- Sessions: opaque random server-side session tokens stored hashed in `user_sessions`; rotating on login/privilege change; immediate revocation on logout/password change/reset/disable; proposed 12 h idle / 30 d absolute expiry; `HttpOnly`, `Secure`, `SameSite=Lax` cookie + CSRF token on every state-changing request + strict Origin checks. No browser JWTs/localStorage tokens.
- Fresh sign-in: approvals, export, account deletion, email change require recent credential confirmation (proposed `POST /auth/reauth`, 15-minute window; otherwise `403 reauthentication_required`).
- RBAC: `student` and `admin`; least privilege. Every owned record has `user_id NOT NULL`, RLS enabled, app DB role cannot `BYPASSRLS`, composite ownership FKs on child rows, per-user Redis/cache keys, scoped repositories; another user's resource → `404`. Admin endpoints use public interfaces only and cannot open student documents by default; admin actions audited.
- Agents/workers run with explicit `user_id` capability context; they cannot call approval/consumption/declaration/submit paths or use admin/DB credentials beyond least privilege.

### 17.2 Chrome extension security

- MV3, permissions only `storage`, `alarms`, `scripting`; per-portal host access; no `history`/`cookies`/`debugger`/`webRequest`/`<all_urls>`, no remote code, no `eval`; CSP `script-src 'self'`.
- Pairing: one-time code, **5-minute expiry**, single use, rate-limited/audited; exchanged for revocable bearer token hashed server-side; token valid only on `/api/v1/browser/*`, stored in `chrome.storage`, never exposed to content scripts/pages; revoked immediately stops polling/results and cancels pending commands.
- Origin binding to the approved application destination HTTPS origin; redirects/navigation away abort; low confidence/changed layout stops and asks student; never guesses.
- CAPTCHA, OTP, identity verification, login, and legal declarations are always completed by the student; never bypass or automate them. The extension pauses and notifies.
- Attachments via short-lived one-time signed download URLs for active command with manual attach fallback; never scrape credentials or alternate login pages.
- Submit: server grant only for live, unexpired, unconsumed, hash-matching approval after readback; click once; interrupted/lost response → `Submission Unconfirmed`; no auto-retry.
- Portal policy `allowed` only when explicitly reviewed; default `unknown` → manual mode; never automate portals that forbid it.

### 17.3 External input, uploads, and safe fetching

- Uploads: allow-list proposed PDF/PNG/JPEG with magic-byte verification; max proposed 20 MB; 20 uploads/hour (PDF); private storage; malware scan `pending → scanning → clean/infected/failed` and only `clean` usable; isolated parsing/OCR with CPU/memory/time limits; no macros/executable/XXE/external entity resolution; password-protected files fail gracefully; infected files quarantined, never downloadable.
- Downloads: authorize owner then issue short-lived signed URL (proposed ≤5 minutes); never expose storage keys; soft-deleted/deleted files not downloadable; purge files on lifecycle/hard delete/account deletion.
- Inferred URLs/links in documents are never auto-fetched.
- Safe fetch (verification/research workers): HTTPS only; reject credentials in URL, nonstandard ports, file/ftp/data schemes; resolve DNS and block private/loopback/link-local/multicast/reserved/metadata IPv4/IPv6; re-resolve/re-check after every redirect; cap redirects (proposed 5), response size (proposed 10 MB), connect/total timeouts (proposed 5 s/30 s); allowed content types HTML/PDF/text only; never send credentials/cookies or execute fetched scripts; no authenticated portal fetching from workers. Playwright only in workers for public JS-only pages under same egress/no-credential rules.
- Outbound production egress allow-list where feasible; no fetched content treated as instructions or executed.

### 17.4 AI security and privacy

- Consent gate: document text reaches an LLM provider only after explicit recorded, revocable student consent; without consent deterministic extraction/OCR runs and state is `skipped_no_consent`.
- Untrusted content delimited/labeled as data; system/developer instructions separated; reading/extraction steps have no side-effect tools; strict Pydantic output validation plus semantic checks (verbatim quote present on page, no invented fields); invalid output retried max 2 then human review.
- Tool permissions enforced in code via declared agent registration (no generic shell/HTTP/SQL tools); **no agent can approve, consume approval, declare, or submit**; eligibility/matching decisions deterministic; unknown never pass.
- Budgets: per-user/per-day token/cost limits checked before calls; every LLM call logs tokens/cost/model/schema version without raw content; budget exhaustion pauses safely.
- Prompt-injection attempts treated as untrusted data; don't rely on detection as a primary control; injection corpus tests required.
- Privacy: minimize data in prompts; no passwords/tokens/portal credentials/other users' data/secrets; no selling data; no third-party advertising trackers; privacy notice/DPA/legal review before public launch; export/delete flows with fresh sign-in; retention/backup rules per [07 §10](../architecture/07-security-and-privacy.md) (deleted data leaves backups within 30 days).

### 17.5 Secrets, cryptography, and logging security

- TLS 1.2+ everywhere externally; encryption at rest for DB/object storage/backups (production platform responsibility); KMS/secret manager for secrets.
- Keep secrets out of source code and Git history: never commit secrets; `.env.example` names only; production secrets injected at runtime; rotate per runbook; owner-supplied LLM/search keys encrypted/secret-managed and never returned/logged.
- Password hashing Argon2id; high-entropy tokens hashed with SHA-256/HMAC + server pepper (proposed) in secret manager; CSRF tokens ≥256 bits (proposed); application version SHA-256 hash covers canonical answers + document checksums + declarations + destination; artifact/snapshot content hashes stored.
- Logredaction mandatory (§10); Sentry PII scrubbing; secrets not in error messages/stack traces/client bundles/extension storage except scoped token in `chrome.storage`.
- Record security-sensitive actions (authentication events, approvals, admin actions, extension pairing/revocation, document access changes) in the append-only audit log; least-privilege audit/log access; incident response runbook (detect/contain/eradicate/recover/notify/review) and alerting per [07 §11](../architecture/07-security-and-privacy.md).

### 17.6 Abuse, limits, and operations

- Rate limits fixed by PDF: login **5/min**, uploads **20/hour**, scholarship search **60/min**, approvals **10/hour**, command results **120/min**; other endpoints get proposed per-IP/user/connection limits from [05 §5](../architecture/05-api-design.md); over-limit → `429` + `Retry-After`.
- Storage quota/upload limits and safe-fetch limits enforced server-side via validated config.
- Backups/PITR: RPO ≤15 min, RTO ≤4 h; restore drills at Phase 12; deleted data leaves backups within 30 days; no real data/secrets in local/CI/staging.
- CI gates: secret scan, dependency vulnerability scan (Python + npm), SAST/lint/types, `import-linter`, migration checks, contract drift, auth/CSRF/rate-limit/two-user isolation/uploads/SSRF/AI injection/approval/submission/extension security tests.
- **Never submit to real scholarship portals in automated tests.** Security issues are handled responsibly; add a security contact/process before public launch (O-13).
- Any new external integration, uploaded file type, portal policy permission, admin capability, or agent tool requires a threat-model/doc update and security review before merge.

## 18. Definition of Done for every module

A module or module change is **Done** only when all applicable checks below are satisfied and evidenced in the PR. "All tests pass" means the module's tests **and every earlier phase's regression tests**.

### 18.1 Design and architecture

- [ ] Module is one of the 11 approved modules (or an approved change to them); responsibilities and owned tables match [02 §4](../architecture/02-system-architecture.md)/[09 §2](../architecture/09-project-structure.md); no undocumented ownership.
- [ ] Module uses `api/application/domain/infrastructure/public.py` layers; cross-module imports only via `public.py`/events; dependency direction matches allowed graph; `import-linter` green.
- [ ] Architecture invariants §2 respected: no microservices, no RAG/vector DB v1, one monolith image/process roles, single scheduler, independent MV3 extension rules where applicable.
- [ ] Hard-to-reverse decisions (sync/async DB, new schema/table, provider/tooling changes, boundary/contract changes) recorded in an ADR or updated architecture doc with owner approval; **Proposed** items remain labelled until approved.
- [ ] Module README documents purpose, owned tables, public interface, events, config/env, permissions, tests.

### 18.2 Implementation quality

- [ ] Formatting, lint, type checks clean; typed boundaries; Pydantic v2 schemas at boundaries; SQLAlchemy 2.x style; no dead/debug/commented-out code; no secrets; no unnecessary dependencies.
- [ ] Transactions/outbox/idempotency/concurrency rules implemented; no external I/O in DB transactions; state + event atomic; retries bounded/backoff; submit never retried.
- [ ] Errors mapped to stable problem-details codes/statuses; fail-safe states enforced; no stack traces/internal leak; logs structured/redacted; correlation/traces propagate.
- [ ] Config read only through validated typed settings; `.env.example` updated; production safety gates fail fast.
- [ ] Code is accessible where UI; status text labels; responsive phone/desktop; loading/empty/error states; no client-only bypass of server rules.

### 18.3 Database and migrations (if module owns/changes tables)

- [ ] Ownership class/RLS/composite ownership FKs applied; `user_id NOT NULL` on owned tables; shared catalogue has no PII; app role not `BYPASSRLS`; audit/log immutability/append-only preserved.
- [ ] UUID PKs, `timestamptz`, numeric money, canonical snake_case enums, constraints/indexes justify invariants/queries; naming conventions followed.
- [ ] Alembic migration linear/reviewed/expand→contract; tested on empty DB and previous release; RLS/policies in same migration; previous release compatibility/rollback notes included; no unapproved destructive change.
- [ ] Two-user isolation tests for every owned table/endpoint; constraint/trigger/partial-unique tests added.

### 18.4 API and contracts

- [ ] Endpoints under `/api/v1`, plural/kebab paths, snake_case fields, strict validation, cursor pagination rules, idempotency/optimistic concurrency where applicable.
- [ ] Authn/authz/scoping/CSRF/Origin/rate limits enforced; cross-user `404`; fresh re-auth for sensitive actions; problem details shape/codes correct.
- [ ] OpenAPI 3.1 regenerated and committed; generated TypeScript types updated and consumed by web/extension; shared browser command schemas updated; contract drift check green; no hand-written duplicate DTOs.

### 18.5 AI and agent steps (if module registers agents/workflows)

- [ ] Agent step registered with typed input/output schemas, declared tools/permissions, max attempts, timeout, budget ceiling, consent requirements; reading/extraction steps have no side-effect tools.
- [ ] Shared envelope respected; schema/evidence validation (verbatim quote on official page, no invented facts); invalid output retried ≤2 then human review; budget/timeout/backoff implemented; token/cost logged without raw content.
- [ ] Agent cannot approve, consume approval, declare, or submit; AI cannot mutate preferences or confirm facts for student; injection scenarios tested; recorded provider replies used in tests.

### 18.6 Browser extension (if extension/browser module affected)

- [ ] MV3 manifest permissions minimal (`storage`, `alarms`, `scripting`); per-portal host access; no forbidden permissions/remote code/eval; CSP restrictive.
- [ ] Typed command protocol (`inspect/fill/select/attach/next/readback/submit`) validated against shared schemas; server-held state + polling alarms; resumable after service-worker/browser restart.
- [ ] Origin guard before DOM actions; redirect/off-origin abort; low confidence/changed layout stops; CAPTCHA/OTP/login/declarations pause for student; never guesses/cross-tab harvests.
- [ ] Pairing/token scope/revocation; token isolation in `chrome.storage`; commands expire; duplicate/out-of-order results rejected.
- [ ] Submit grant requires live/hash-matching approval + readback; click once; unclear result `Submission Unconfirmed`; no auto-retry.
- [ ] Unit tests for guards/executors and fake-portal E2E coverage for changed behavior; extension build/CSP/manifest checks pass.

### 18.7 Tests and verification

- [ ] Unit tests for pure rules/domain behavior; integration tests for repositories/constraints/RLS/outbox/migrations; API/contract tests for endpoints/errors/auth/CSRF/rate limits; security tests for changed boundaries; AI recorded cases; extension/web tests as applicable.
- [ ] Required safety invariants (§2.4) tested for this module/change; regression test added for bug fixes; coverage meets floor (§12) and safety paths have behavior coverage.
- [ ] Tests deterministic (time injected/frozen, no sleeps), use synthetic fixtures/fake portal/recorded LLM outputs; no real portals/credentials/student data/paid live calls in default CI.
- [ ] Actual commands and results recorded in PR; skipped/waived tests have reason/approver; no unexecuted claims; full CI green including earlier-phase regression suites.

### 18.8 Security, privacy, and operations

- [ ] Security/privacy checklist §16.3/§17 reviewed; threat model/docs updated for new trust boundaries/inputs/integrations; secrets/log redaction verified; audit events added where required.
- [ ] `.env.example`/config docs valid; deployment/rollback/runbook updates done; migrations/backup impact considered; observability (logs/metrics/alerts) covers new failure modes; alerts/dashboards updated when needed.
- [ ] No real data/credentials in local/CI/staging; no secrets in git/PR; no dependency vulnerabilities unaddressed (or explicit approved exception documented).

### 18.9 Review and phase gate

- [ ] PR description complete (Summary, Changes, Tests, Acceptance criteria); conventional commits; diff reviewed; no unrelated files.
- [ ] At least one owner/reviewer approval; all blocking comments resolved; required checks green; **no self-merge/auto-merge**.
- [ ] Demo/evidence produced for module/phase; **Phase gate:** feature demo, actual test evidence, docs/ADR/contracts synced, and **explicit owner go-ahead** before starting the next phase. Passing CI alone does not satisfy Done.

## 19. Enforcement, exceptions, and maintenance

### 19.1 Automated enforcement (wired in Phase 1B)

The repository does not yet contain code or CI. Phase 1B must implement gates enforcing this standard; expected checks:

| Area | Expected gate |
|---|---|
| Python quality | Ruff format/lint, mypy strict, pytest (unit/integration/API), `import-linter` contracts, Alembic migration check (empty + previous), dependency audit, secret scan. |
| Web/extension | ESLint/Prettier, TypeScript `tsc --noEmit`, Vitest/RTL, build, extension manifest/permission/CSP checks, contract/generated-types drift, Playwright fake-portal E2E, accessibility checks. |
| Contracts/data | OpenAPI committed and drift-free; generated TS types drift-free; browser command schemas shared; migration safety checks. |
| Security | Secret scanning, dependency vulnerability scans, two-user isolation, auth/CSRF/rate-limit, upload/SSRF/AI/approval/submission/extension security suites per phase. |
| Architecture | Module boundary `import-linter` rule; review checklist for non-automatable invariants (no microservices, no agent approval/submit, fail-safe states, human-in-the-loop). |

Local command names will be defined by package scripts/CI config in Phase 1B; until then documentation-only changes are checked by diff/link/diagram validation and review. No check may be bypassed silently; required checks stay branch-protected on `main` and integration branches (`develop`, active `model/*`) once configured.

### 19.2 Exceptions and waivers

- Exceptions to this standard require explicit owner/reviewer approval documented in the PR with rationale, scope, expiry/review date, and residual risk. Do not weaken mandatory security controls, architecture rules (§2), or safety invariants (§2.4) via an exception.
- If a standard or architecture rule is wrong or impractical, open a PR that updates this doc/ADR and explains the change; do not diverge quietly in code.
- Generated code and third-party code are exempt from formatting/naming rules where generation dictates style, but must still pass security/contract/ownership checks and never be hand-edited.

### 19.3 Maintenance

- Review this document at every phase gate and whenever an ADR changes architecture, tooling, environment, or security rules. Update it in the same PR as the change it governs.
- Keep §1 baseline findings accurate when Phase 1B adds tooling/configs/code: replace "planned" with actual paths/commands and record tool versions/tooling choices.
- Keep links to architecture docs valid; update anchors/paths when docs move; validate Markdown links and Mermaid blocks in CI.
- Proposed items in [12 — Risks and open questions](../architecture/12-risks-and-open-questions.md) remain open until approved; when approved, update the affected architecture docs, this standard (if it changes tooling/limits), and tests together.
