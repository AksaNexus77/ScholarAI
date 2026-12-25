# 02 — System Architecture

> **Status:** Phase 1 architecture baseline — draft for approval.
> **Primary reference:** PDF §2–§4, §7, §11–§12. Proposed elaborations are marked **Proposed**.

## 1. Architectural goals and constraints

| Goal | Consequence |
|---|---|
| Mandatory architecture: **modular monolith + separate background workers + independent Chrome extension** | One backend codebase; workers are processes of the same monolith, not services; extension is a separate MV3 package. |
| Strict module boundaries | Each module has `api / application / domain / infrastructure` layers; other modules import only `public.py` or subscribe to domain events; `import-linter` in CI enforces it. |
| Correctness over autonomy | Deterministic rules decide eligibility and funding status; AI extracts, drafts, and plans only within scoped tools; human gates at facts, review, and submission. |
| Safe multi-user foundation | Every owned row has `user_id NOT NULL` with PostgreSQL RLS, composite ownership keys, scoped repositories, and per-user cache keys. |
| Low operational burden at v1 | One deployable image, Docker Compose locally, PostgreSQL + Redis + S3-compatible storage; no microservices, no vector database, no RAG. |
| Reliability of asynchronous work | Outbox + Celery with idempotent tasks, bounded retries, timeouts, resumable server-side state, single scheduler. |

## 2. System at a glance

| Part | Job (PDF §1) | Process / artifact |
|---|---|---|
| **Web app** | Dashboard, review and approval centre | Next.js app (`apps/web`) |
| **API** | All business rules and data access; REST `/api/v1` | FastAPI process from the monolith image (1..n replicas) |
| **Worker** | Research, verification, documents, matching, deadlines, notifications, AI workflows | Celery worker processes from the **same monolith image** |
| **Scheduler** | Periodic jobs (deadlines, outbox sweep, stale workflow recovery) | Celery Beat — **exactly one** replica |
| **Chrome extension** | Executes a small set of allowed page actions in the student's browser | TypeScript MV3 package (`apps/chrome-extension`) |
| **PostgreSQL** | Records, constraints, RLS, full-text search | Primary datastore |
| **Redis** | Celery broker, rate limiting, short-lived caches/locks | Queue and ephemeral state (not source of truth) |
| **Object storage** | Student documents, source snapshots, receipts | Local folder in dev; S3-compatible in production |
| **External services** | LLM provider, search API, official scholarship sites, email | Reached only through adapters with egress controls |

The web app and the extension **talk only to the API**. Workers never expose HTTP; the extension never calls an LLM.

## 3. Runtime and process model

### 3.1 One codebase, one image, three process roles

```text
scholar (Python package)
   ├── python -m scholar.main              → API process (HTTP :8000)
   ├── celery -A workers.celery_app worker → worker process(es)
   └── celery -A workers.celery_app beat   → scheduler process (exactly 1)
```

- **API process:** handles HTTP requests, authentication, authorization, validation, synchronous use cases, and enqueues/records asynchronous work. It may also dispatch the outbox (or a dedicated beat task does; see §7.5).
- **Worker process:** executes Celery tasks. Tasks are **thin adapters** in `workers/` that parse the job envelope and call application services in `scholar.modules.*`. Business logic lives in the monolith.
- **Scheduler process:** Celery Beat emits periodic tasks. It contains no business logic.
- All three run the **same image** and the **same code version**; there is no API/worker version skew.

### 3.2 Why not microservices now

- PDF decision: *Modular monolith (microservices rejected): required; simpler to run and debug.*
- One transaction boundary keeps the **outbox** pattern simple: state change + event record commit atomically.
- Workers scale horizontally by queue without network boundaries between modules.
- A module may be extracted later **only** when traffic, team structure, or operational requirements justify it (PDF §11). Extraction candidates would be `scholarships` (research/fetch load) or `documents` (processing load); neither is justified at v1.

### 3.3 Request and trust boundaries

| Boundary | Control |
|---|---|
| Browser → Web/API | TLS; HttpOnly session cookie + CSRF for web; security headers; CORS restricted to the web origin. |
| Extension → API | HTTPS; bearer token scoped to `/api/v1/browser/*`; revocable; short-lived pairing code (5 min). |
| Web/API → Postgres, Redis, object storage | Private network; least-privilege roles; TLS where supported. |
| Workers/scheduler → Postgres, Redis, object storage | Same private network; separate DB role where practical; no inbound public access. |
| Workers → internet (official sites, search API) | Egress through a safe-fetch adapter: HTTPS only, block private/link-local addresses, re-resolve and re-check on every redirect, size and time limits. |
| Backend → LLM provider | Adapter; only data allowed by consent; prompts treat all fetched content/files as untrusted data; budgets and logging. |

## 4. Modular monolith: module catalogue

### 4.1 Module contract

Each module is a Python package under `apps/api/src/scholar/modules/<module>/`:

```text
<module>/
├── api/              # HTTP routers/controllers, request/response schemas (Pydantic)
├── application/      # use cases, orchestration, transaction boundaries, event handlers
├── domain/           # entities, value objects, business rules, invariants (no I/O)
├── infrastructure/   # SQLAlchemy repositories, external adapters, table models
└── public.py         # the ONLY import surface for other modules: DTOs + service interfaces + events
```

Rules (enforced by `import-linter` in CI):

1. A module may import another module **only** through `public.py` or subscribe to its published domain events. Never import another module's `infrastructure/` or repositories.
2. Dependencies point one way (see diagram below). `ai` depends on no business module; business modules register agent steps with it.
3. `audit` and `notifications` are sinks: they are fed by events, not by direct repository access from other modules.
4. `admin` uses other modules' **public interfaces only**.
5. Events that start jobs are written to the `outbox` table in the **same DB transaction** as the state change. A dispatcher publishes them to Celery; consumers are idempotent.
6. Each module owns its tables and exposes reads through application services; cross-module joins are not allowed.

### 4.2 Modules, ownership, dependencies, and prompt mapping

| Module | Owns (PDF) | Depends on (PDF) | Covers requirements from |
|---|---|---|---|
| **identity** | accounts, roles, sessions | audit | Authentication, User Management |
| **profiles** | profile, academic history, language qualifications, skills, experiences, field taxonomy, preferred fields | identity | Student Profiles, Academic Records, Preferred Academic Fields |
| **documents** | files, versions, extraction, expiry, scan state | identity, ai | Documents |
| **scholarships** | scholarship programmes, cycles, sources, claims/evidence, requirements, funding, verification & discovery workflows | ai | Scholarship Discovery, Scholarship Verification |
| **assessment** | eligibility assessments, matches | profiles, documents, scholarships | Eligibility Assessment, Scholarship Matching |
| **applications** | applications, versions, fields, documents, approvals, submission records | assessment, documents, profiles, ai | Application Management, Application Approval |
| **browser** | pairings, browser connections, commands, results | applications | Browser Connections |
| **notifications** | dashboard notifications (events only) | domain events | Notifications |
| **ai** | workflows, tasks, logs, LLM adapter, budgets, prompt/tool policies | none; modules register agent steps | AI Orchestration |
| **audit** | append-only audit and activity logs | none | Audit Logs |
| **admin** | review queue items, operations views, job inspection | public interfaces only | Administration |

**Mapping note:** the project brief lists 17 capabilities; the PDF consolidates them into 11 modules. No functional capability is dropped. Splitting `identity` into "authentication" and "user management", or `profiles` into "profiles / academic records / preferred fields", is deliberately deferred: those concerns share tables, transactions, and invariants and are cheaper to keep together inside one module (see 12 §3.1).

### 4.3 Allowed dependency direction

```mermaid
flowchart TB
    admin[admin] --> scholarships[scholarships]
    admin --> ai[ai]
    browser[browser] --> applications[applications]
    applications --> assessment[assessment]
    applications --> documents[documents]
    applications --> profiles[profiles]
    applications --> ai
    assessment --> profiles
    assessment --> documents
    assessment --> scholarships
    scholarships --> ai
    documents --> ai
    documents --> identity[identity]
    profiles --> identity
    identity --> audit[audit]
    events{{domain events}} --> notifications[notifications]
```

> Same edges as PDF Diagram 2 ("arrows mean uses"). `audit` also receives audit events from every module (edge omitted in the PDF diagram for readability); `admin` uses public interfaces only. Full diagram set in [03 — System diagrams](03-system-diagrams.md).

### 4.4 Module responsibilities in detail

**identity** — registration, email verification, login/logout, password reset, Argon2id hashing, rotating server-side sessions, optional TOTP, roles (`student`, `admin`), account status, self-service export and deletion. Emits `user.registered`, `user.email_verified`, `user.account_deletion_requested`, `session.revoked`. *(Email verification, password reset, export, and deletion endpoints/tables are proposed elaborations; see 04/05/12.)*

**profiles** — personal profile, academic records, language qualifications, skills, experiences, the hierarchical field taxonomy, and preferred fields (taxonomy refs and custom text). Emits `profile.updated`, `academic_record.changed`, `language_qualification.changed`, `preferred_fields.updated`; these events invalidate assessments and approvals that depended on them.

**documents** — upload intake, validation, malware scan orchestration, private storage, immutable document versions, metadata, expiry, OCR/text extraction via the Document Agent, requirement matching, signed short-lived download URLs. Never forces an upload. Emits `document.version_added`, `document.deleted`, `document.expired`.

**scholarships** — shared catalogue of Master's programmes and intake cycles, discovery workflow trigger, source fetching, snapshots, claims with verbatim quotes, requirements, funding, verification state, deadline rules and re-checks, per-portal automation policy. Emits `scholarship.cycle_verified`, `scholarship.cycle_changed`, `scholarship.deadline_approaching` (30/14/7/3/1 days).

**assessment** — deterministic eligibility rules (`pass` / `fail` / `unknown`; unknown ≠ pass), missing-item detection, input hashing, matching score + reasons using preferred fields. Re-runs on profile/doc/scholarship changes. Emits `assessment.completed`, `match.created`, `application.gaps_identified`.

**applications** — per-student application pipeline for a cycle, immutable version snapshots with SHA-256, review/approval state machine, single-use 24-hour hash-bound approvals, voiding on material change, submission records, manual-apply path. Emits `application.version_created`, `application.ready_for_review`, `application.approval_created`, `application.approval_voided`, `application.submitted`, `application.submission_unconfirmed`.

**browser** — pairing codes (5-minute TTL), connection tokens (revocable, scoped to browser endpoints), typed command queue (`inspect`, `fill`, `select`, `attach`, `next`, `readback`, `submit`), acknowledgement/result recording, ordering and expiry. Emits `browser.connection_paired`, `browser.connection_revoked`, `browser.command_failed`, `browser.submit_result`.

**notifications** — consumes domain events, maps them to dashboard notifications with dedupe keys, read state, and deep links; no LLM. Primary channel is the dashboard (email only for account flows unless later approved).

**ai** — workflow state machine, task queueing, per-user/per-day budgets, LLM provider adapter, prompt/tool policy registry, structured output validation, retries, human review routing, token/cost logging. Exposes a registration point for agent steps; owns no business rules.

**audit** — append-only audit log (actor, action, entity, metadata, timestamp, request/correlation id). Written via events/application service; the application DB role has no UPDATE/DELETE grant on `audit_logs`. Never stores secrets or full document contents.

**admin** — review queue (verification conflicts, low-confidence extraction, invalid agent outputs after retries), failed-job inspection, operations. Calls only public interfaces.

### 4.5 Domain events and transactions

- Every state-changing use case opens one DB transaction: writes its own aggregates, inserts the `outbox` row(s), and commits.
- The outbox dispatcher reads unpublished rows in order (`FOR UPDATE SKIP LOCKED`), publishes to Celery/event handlers, and marks `published_at`. At-least-once delivery is assumed; handlers are idempotent via `idempotency_key` or natural keys.
- Consumer failure leaves the job for retry; poison messages land in the failed-job list/review queue.
- Events carry IDs and minimal metadata, never full document contents; consumers fetch what they need through module public interfaces under the owning user's scope.

## 5. Technology stack and rationale

PDF §2 choices (adopted; alternatives in [11 — Architecture decisions](11-architecture-decisions.md)):

| Area | Choice | Why (short) |
|---|---|---|
| Web | Next.js, React, TypeScript, Tailwind, accessible Radix-based components | Mature ecosystem, typed UI, accessible primitives, dashboard-heavy product. |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, Alembic | Prompt preference; typed schemas shared with agent outputs; mature ORM/migrations. |
| Data | PostgreSQL with full-text search | Relational invariants, RLS, JSONB for rules/criteria, FTS is enough for structured catalogue. |
| Jobs | Celery with Redis; Celery Beat for schedules | Mature retries/routing/scheduling (PDF decision vs Dramatiq); idempotent tasks required. |
| Files | Local folder in development, S3-compatible storage in production | Simple dev; private, versioned, signed URLs in production. |
| Parsing | PDF text extraction first; Tesseract OCR for scans | Cheapest path first; OCR only when needed. |
| Fetching | HTTP client; Playwright in workers only for public pages that need JavaScript | Avoid browser overhead; Playwright never touches student portals (extension only). |
| Extension | TypeScript, Manifest V3 | Required by prompt; MV3 constraints handled by polling + resumable server state. |
| Operations | Docker Compose, GitHub Actions, JSON logs, OpenTelemetry, Sentry | Simple deployment; CI gates; structured observability. |
| Retrieval | **No RAG or vector database in v1** | Scholarship facts are structured records with claims/evidence; avoids unverifiable retrieval and extra infra. |

**Data stores**

- **PostgreSQL** is the source of truth for everything (including job/workflow state, sessions, notifications, audit, outbox).
- **Redis** is ephemeral: Celery broker, rate-limit counters, short-lived locks/caches. Loss of Redis must not lose business data; workflow state is recoverable from PostgreSQL. Rate-limit keys use per-user scoped names.
- **Object storage** holds private binaries: document versions, source snapshots, submission receipts. Access only via short-lived signed URLs after authorization.

## 6. Background workers

### 6.1 Why Celery + Redis is justified

- Multiple long-running workloads must not block HTTP: web research/fetching, OCR/parsing, LLM calls, full re-assessment and matching, notification fan-out, deadline sweeps.
- PDF requires Celery + Redis + Beat unless a justified alternative exists. Alternatives evaluated: Dramatiq (simpler, fewer built-ins; PDF chose Celery for mature retries, routing, scheduling), RQ (less scheduling/routing), cloud queues (extra lock-in), Postgres-only queue (no ecosystem/Beat; competes with OLTP).
- Redis is justified because Celery needs a broker and Beat schedule coordination benefits from a fast store; it also serves rate limiting. The task queue is **not** a second source of truth: every job is tied to a DB row with status, and all tasks are idempotent.

### 6.2 Job families and queues (Proposed queue names)

| Queue | Workload | Trigger | Typical duration | Notes |
|---|---|---|---|---|
| `research` | Discovery/search, candidate fetching | User workflow / scheduled refresh | Seconds–minutes | No user documents; no side-effect tools beyond search/fetch. |
| `verification` | Official page fetch, snapshot, claim extraction and quote checks | After research finds candidates; manual verify | Seconds–minutes | Writes only scholarship claims/sources via scholarships module. |
| `documents` | Malware-scan follow-up, text extraction, OCR, expiry update | `document.version_added` | Seconds–minutes | Needs recorded LLM consent before sending text to an LLM. |
| `assessment` | Eligibility rules, matching, gap detection | Profile/doc/scholarship/job events | Seconds | Deterministic; may fan out per user × cycle. |
| `ai` | Orchestrated agent steps that call an LLM (document extraction, drafting, browser planning, claim extraction assistance) | Workflow tasks | Seconds–minutes | Budget-checked; validated structured output. |
| `notifications` | Notification creation/dedupe | Domain events, deadline sweep | Sub-second | No LLM. |
| `maintenance` | Outbox dispatch, stale-workflow sweep, expired command cleanup, failed-job triage tasks | Beat | Sub-second–seconds | Single scheduler emits; handlers idempotent. |

Queue names are a design proposal; the PDF fixes only "Celery with Redis; Celery Beat for schedules" and "add workers by queue when backlog grows".

### 6.3 Job envelope, idempotency, and tracking

Every asynchronous job is backed by an `agent_workflows` / `agent_tasks` row (or is a system task recorded with its own dedupe key) and carries:

```json
{
  "workflow_id": "uuid",
  "task_id": "uuid",
  "user_id": "uuid",
  "type": "scholarship.verify_cycle",
  "idempotency_key": "verify:cycle:<cycle_id>:revision:<n>",
  "schema_version": 1,
  "attempt": 1
}
```

- **Status tracking:** workflows and tasks expose `queued → running → waiting_human → succeeded | failed | cancelled` (proposed enum; PDF requires `status`). The dashboard's *AI Agent Activity* reads these through the AI module.
- **Idempotency:** unique `idempotency_key` per logical unit of work; handlers check state before side effects (e.g., do not create a second claim, notification, command, or submission record). External side effects (LLM calls, file writes) are made resumable by persisting step outputs before continuing.
- **Retries:** network errors use exponential backoff with jitter; invalid LLM output is retried **twice**, then routed to human review; permanent errors (policy, authorization, invalid input) fail without retry. `acks_late` + retry limits; poison messages recorded in the failed-job list.
- **Submit is never auto-retried** (PDF approval rule 5).
- **Timeouts:** per task soft/hard limits; fetch timeouts/size limits; LLM call timeouts. Expired leases are recovered by the sweep.
- **Resumability:** workflow state lives in PostgreSQL, not in worker memory. A killed worker leaves a `running` task with a lease; the sweeper re-queues it. Browser commands survive MV3 service-worker suspension because the extension polls the API and server holds state.
- **Failure handling & logging:** each attempt logs structured events (task id, workflow id, user id, attempt, latency, outcome, tokens, cost) with secrets and document text redacted. Failures increment `attempt`, record error class/message, and either reschedule with backoff or move to review/failed list.
- **Outbox dispatch:** periodic task publishes unsent outbox rows. If dispatch fails, rows remain unpublished and are retried; handlers are idempotent.
- **Monitoring:** queue depth/age per queue, task failure rate, retry counts, LLM spend per user/day, fetch failure rate per source, oldest `queued` task. Alerts on backlog, budget use, and repeated failures (PDF §10–§11).

### 6.4 Scheduled jobs (Celery Beat — exactly one scheduler)

| Schedule | Job | Source |
|---|---|---|
| Daily (or finer where needed) | Deadline sweep: notify at **30, 14, 7, 3, 1 days** before `deadline_at` (in the cycle's stored time zone), mark expired cycles `deadline_expired`, dedupe notifications | PDF |
| Every minute | Outbox dispatcher (`published_at IS NULL`) | PDF outbox |
| Every few minutes | Stale workflow/task/command sweeper (re-queue expired leases, expire unanswered browser commands, mark interrupted submit `submission_unconfirmed`) | Proposed (PDF requires resumability/expiry) |
| Periodic | Source re-verification of active cycles / expiry of stale `verified_at` (schedule configurable; source failures tracked) | Proposed (PDF evidence requires date + rechecks) |
| Daily | Housekeeping: expired pairing codes, expired sessions/tokens, old rate-limit keys (this last one in Redis) | Proposed |

## 7. AI orchestration layer (summary)

- The orchestrator is a **persisted state machine** in the `ai` module: workflow → tasks → agent steps. Agents are functions with Pydantic input/output schemas registered by modules; they are not services.
- Shared contract: `{workflow_id, task_id, user_id, input, schema_version}` in; `{status, output, evidence, errors}` out.
- Profile, Notification, and Tracking handling (and Eligibility/Matching decisions) are deterministic code; LLMs are used only where extraction/drafting/planning needs language understanding, always behind schemas and permissions.
- **No agent can approve or submit.** Details and all 10 agents: [06 — AI agent architecture](06-ai-agent-architecture.md).

## 8. Chrome extension integration (summary)

- Separate MV3 package; pairs via a 5-minute one-time code → revocable token scoped to browser endpoints only.
- Polls `GET /api/v1/browser/commands`; executes typed commands on the HTTPS origin bound to the application version's destination; reports results via `POST /api/v1/browser/commands/{id}/result`.
- Never calls an LLM, never runs downloaded code, never accesses history/cookies/debugger.
- On submit: server issues a submit grant only for a live, unexpired, unconsumed approval whose hash still matches the version and whose dependency fingerprint is unchanged; extension reads the form back, and only if it matches the approved hash does it click submit **once**.
- Details: [03 — System diagrams](03-system-diagrams.md), [06 — AI agent architecture](06-ai-agent-architecture.md), [07 — Security and privacy](07-security-and-privacy.md).

## 9. Key flow walkthroughs

### 9.1 Document upload → re-evaluation

1. `POST /api/v1/documents` (multipart, category) → API stores upload in private storage, creates `student_documents` + `document_versions` (version 1, `scan_state=pending`) and an outbox event → `202` with id + `scan_state`.
2. Worker scans (allow-list, type/size, malware) → sets `scan_state`; enqueues extraction (OCR only if needed) if student consent exists for LLM processing; otherwise deterministic metadata extraction only.
3. Extracted facts are returned to the student for confirmation before being used as profile facts (PDF Document Agent gate).
4. `document.version_added` triggers `assessment` re-evaluation for affected cycles; matches/gaps update; notifications are created for resolved or still-missing items.
5. Profile remains fully usable with zero documents.

### 9.2 Discovery → verification → assessment → match

1. Student triggers discovery (`POST /api/v1/workflows/discovery`) or scheduler refreshes: `ai` workflow → Research Agent → candidate URLs (fields, countries, official domains).
2. Verification Agent fetches pages via safe fetch (HTTP client; Playwright only for public JS pages), snapshots content, extracts claims with verbatim quotes, and writes them through the `scholarships` public interface. Claims whose quote is not on the page are rejected; conflicts go to the admin review queue.
3. A cycle becomes **Verified Fully Funded** only with A1 evidence from an official domain for the current cycle; otherwise it stays **Funding Needs Verification**.
4. `scholarship.cycle_verified` → assessment runs deterministic eligibility (pass/fail/unknown), computes missing items, and the Matching Agent produces score + reasons using preferred fields.
5. New matches/gaps/missing documents become notifications in the dashboard.

### 9.3 Approval → submission verification

1. Application reaches **Ready for Review**; student reviews every field, document, declaration, and destination.
2. Student ticks declarations personally and clicks **Approve & Apply** after fresh sign-in. Server verifies version hash, completeness, no live approval, dependency fingerprint; creates an approval for that version hash with `expires_at = now + 24h`.
3. Any material change (profile, documents, scholarship rules, destination, answers) voids the approval (`voided_at`) and returns the application to preparation.
4. Browser Agent plans allowlisted commands on the bound origin; extension fills, attaches approved files via short-lived links, and reads the form back.
5. Server compares readback with the version hash; mismatch voids approval. If unchanged and approval still live, extension receives the `submit` grant and clicks submit exactly once.
6. Result is reported: recognised confirmation → **Submitted** + `submission_records` (`reference`, `receipt_key`); unclear/absent → **Submission Unconfirmed** (never retried automatically). Student then records **Under Review / Accepted / Rejected** updates.

## 10. Cross-cutting concerns

| Concern | Approach |
|---|---|
| Configuration | Environment variables, validated at application start (fail fast); `.env.example` lists names only; production secrets in a secret manager. |
| Errors | API uses problem details (`application/problem+json`); domain errors map to 401/403/404/409/422/429 and 413/415 for uploads; background failures recorded on tasks with redacted messages. |
| Logging | JSON logs with correlation/request id, user id (pseudonymous where possible), module, action; never log secrets, tokens, passwords, full document text, or raw LLM prompts containing personal data. |
| Tracing/metrics | OpenTelemetry spans across API → outbox → task → agent step; metrics for latency, errors, queue age, job failures, source failures, cost. |
| Error tracking | Sentry with PII scrubbing. |
| Concurrency | Optimistic concurrency on mutable resources (`409` stale version); partial unique indexes (one live approval per version, one application per user+cycle, one match per assessment). |
| Time | Store timestamps in UTC (`timestamptz`); carry the scholarship cycle's source time zone separately for deadline interpretation. |
| Accessibility & UX | PDF dashboard baseline (see 01 §4.9); status text labels; web only talks to API. |

## 11. Evolution rules

- Keep the modular monolith until a **measured** trigger occurs (queue backlog sustained, LLM/fetch load saturating API, separate team ownership, compliance boundary).
- When extraction is justified: extract along module boundaries, keep the same `public.py` contracts as the service interface, move the module's tables, replace in-process calls with an adapter, and keep the outbox for events. Do not split the database per service by default.
- Worker processes scale by adding replicas per queue. Scheduler stays at exactly one replica.
- Add revisions to the architecture docs before changing these rules.
