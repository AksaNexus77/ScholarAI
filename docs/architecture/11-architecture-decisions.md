# 11 — Architecture Decision Records

> **Status:** Phase 1 baseline — **draft for approval**. Status values:
> - **PDF baseline** — decision already made in the primary reference PDF (§11 decision table or explicit architecture text); still pending overall Phase 1 approval.
> - **Proposed** — addition/elaboration made in this baseline to satisfy the brief or close a gap; needs user approval.
>
> Every decision below should become an individual file in `docs/adr/NNNN-title.md` when implementation starts (see [09 — Project structure §8](09-project-structure.md#8-docs-and-decision-records)).

## 1. Decision index

| ADR | Decision | Alternative(s) rejected/deferred | Reason (short) | Status |
|---|---|---|---|---|
| [001](#adr-001--modular-monolith) | Modular monolith | Microservices | Required; simpler to run and debug; modules extractable later if justified | PDF baseline |
| [002](#adr-002--celery--redis-with-beat) | Celery + Redis + Celery Beat | Dramatiq, RQ, cloud queues | Mature retries/routing/scheduling; tasks must be idempotent | PDF baseline |
| [003](#adr-003--server-side-sessions) | Server-side sessions | JWT in browser | Immediate revocation; simpler CSRF/rotation model | PDF baseline |
| [004](#adr-004--extension-polls-commands) | Extension polls commands | WebSocket | Survives MV3 service-worker suspension; slight latency acceptable | PDF baseline |
| [005](#adr-005--rules-decide-eligibility) | Rules decide eligibility | LLM decides | Deterministic, testable, explainable; unknown ≠ pass | PDF baseline |
| [006](#adr-006--postgresql-full-text-search-no-vector-db-or-rag) | PostgreSQL full-text search; no vector DB/RAG | Vector database / RAG in v1 | Structured catalogue with claims is sufficient; avoids unverifiable retrieval/infra | PDF baseline |
| [007](#adr-007--shared-catalogue-private-applications) | Shared scholarship catalogue; private per-user applications | Copy catalogue per user | No repeated research; clear ownership boundary | PDF baseline |
| [008](#adr-008--state-machine-orchestrator) | Persisted state-machine orchestrator | Autonomous agent framework | Predictable permissions, budgets, resumption, audit | PDF baseline |
| [009](#adr-009--python--fastapi-backend) | Python + FastAPI + Pydantic + SQLAlchemy + Alembic | Node backend, Django, Flask | Brief preference; typed contracts; mature ORM/migrations | Proposed (brief) |
| [010](#adr-010--postgresql-primary-datastore-with-rls) | PostgreSQL primary DB with RLS + composite ownership keys | App-only isolation, SQLite, per-user schemas | Data integrity + defense in depth; multi-user ready | PDF baseline + Proposed details |
| [011](#adr-011--nextjs--react--typescript-frontend) | Next.js + React + TypeScript + Tailwind + accessible components | SPA-only, other frameworks | Mature ecosystem; typed; accessible primitives for dashboard | PDF baseline |
| [012](#adr-012--independent-chrome-mv3-extension) | Independent Chrome extension (MV3), minimal permissions, typed commands | In-page automation service, headless browser worker, remote code | Student's own browser session; no password storage; least privilege | PDF baseline + brief |
| [013](#adr-013--immutable-versions-and-hash-bound-approval) | Immutable application versions + SHA-256 hash-bound single-use approval (24 h) | Free-form submit, editable approved forms, reusable approval | Exact-content consent; prevents unauthorized/changed submissions | PDF baseline |
| [014](#adr-014--outbox-and-idempotent-jobs) | Transactional outbox + idempotent jobs | Direct enqueue inside handlers, exactly-once assumptions | Atomic state+event; at-least-once safe retries | Proposed elaboration of PDF |
| [015](#adr-015--one-image-three-process-roles) | One monolith image with API, worker, scheduler roles | Separate API/worker images, per-queue services | No version skew; simple deploy; scale workers by queue | PDF baseline + Proposed queue names |
| [016](#adr-016--untrusted-content-and-llm-consent-budgets-and-tool-isolation) | Untrusted-content isolation, consent gate, budgets, no-side-effect reading | Agents with broad tools/free browsing | Prompt-injection and cost protection; privacy consent | PDF baseline + Proposed details |
| [017](#adr-017--safe-fetch-and-document-processing) | Safe fetch + allow-listed uploads + PDF-text-then-OCR parsing | Open fetch, unrestricted uploads, browser workers for portals | SSRF/malware limits; cheapest extraction first | PDF baseline + Proposed limits |
| [018](#adr-018--manual-fallback-and-per-portal-policy) | Manual fallback; per-portal policy default unknown → manual | Best-effort automation everywhere | Respect portal rules/security; safety when unsure | PDF baseline + Proposed `portal_policies` |
| [019](#adr-019--one-llm-provider-adapter-owner-supplied-keys) | One LLM provider behind adapter; owner-supplied LLM/search keys | Multi-provider platform, platform-paid inference | Scope/cost control in v1 (A4) | PDF baseline (assumption A4) |
| [020](#adr-020--proposed-schema-additions-approval-required) | Add `one_time_tokens`, `portal_policies`, `research_interests`, review-queue storage | Leave brief requirements unmodeled | Close gaps without altering PDF core tables | **Proposed – needs approval** |

---

## ADR-001 — Modular monolith

- **Status:** PDF baseline (pending overall approval).
- **Context:** The product needs strict separation between identity, profiles, documents, scholarships, assessment, applications, browser, notifications, AI, audit, and admin, but v1 has one real user and a small team. The brief mandates **modular monolith + separate background workers + independent Chrome extension**.
- **Decision:** One Python codebase and deployable monolith organized into 11 modules. Each module owns its tables and has `api / application / domain / infrastructure` layers. Cross-module imports only through `public.py` or published domain events; enforced by `import-linter` in CI. Workers are separate processes of the same monolith, not services.
- **Alternatives considered:** Microservices per domain; modular monolith with no enforced boundaries.
- **Reason:** Required architecture; simpler to run and debug; one transaction boundary makes outbox and consistency straightforward; eliminates network failure modes and distributed tracing overhead for v1.
- **Consequences:** Module discipline must be enforced mechanically or the monolith turns into a ball of mud. Cross-module changes need deliberate contract updates. Extraction later requires moving tables/calls behind adapters, not just splitting deployments.
- **Revisit trigger:** sustained queue/CPU/team/ownership separation or compliance boundary justifies extracting a module (candidates: `scholarships`/research, `documents`/processing) — measure first.

## ADR-002 — Celery + Redis with Beat

- **Status:** PDF baseline.
- **Context:** Research, verification fetching, OCR/parsing, LLM calls, re-assessment, notifications, and scheduling are long-running or periodic and must not block HTTP requests.
- **Decision:** Celery workers with Redis as broker plus **Celery Beat** as the single scheduler. Queues proposed: `research`, `verification`, `documents`, `assessment`, `ai`, `notifications`, `maintenance`. Tasks are idempotent, bounded-retry, and tracked in PostgreSQL (`agent_tasks` / outbox / job status).
- **Alternatives considered:** Dramatiq (simpler, fewer built-ins; PDF chose Celery for mature retries, routing, scheduling); RQ; cloud queues; DB-only queue.
- **Reason:** Mature retry/routing/scheduling features; matches PDF; workers can be added per queue as backlog grows. Redis provides fast broker/rate-limit/cache primitives.
- **Consequences:** Celery's at-least-once semantics demand idempotent handlers and idempotency keys; Redis is not a source of truth; single Beat instance; task code should stay thin.
- **Revisit trigger:** operational burden, reliability issues, or throughput limits measured in Phases 7/11/12; if so, revisit broker/queue only with ADR.

## ADR-003 — Server-side sessions

- **Status:** PDF baseline.
- **Context:** The web dashboard needs secure authentication with immediate revocation (logout, password reset, account disable) and CSRF protection.
- **Decision:** Opaque server-side sessions stored hashed in `user_sessions` with `expires_at`/`revoked_at`; issued as `HttpOnly`, `Secure`, `SameSite=Lax` cookie; rotating sessions; CSRF token required on state-changing requests; fresh re-authentication for sensitive actions. No JWT stored in browser storage.
- **Alternatives considered:** JWT access/refresh tokens in browser storage/cookies.
- **Reason:** Immediate revocation for browser sessions; avoids JWT revocation lists and XSS token-theft exposure from localStorage; simpler mental model.
- **Consequences:** Every authenticated request performs a session lookup (indexed; negligible v1 scale); session store grows but is pruned. Extension uses separate scoped bearer tokens (not web sessions).
- **Revisit trigger:** scaling read pressure from sessions measured; then introduce short-lived signed session cache without changing revocation semantics.

## ADR-004 — Extension polls commands

- **Status:** PDF baseline.
- **Context:** Chrome Manifest V3 service workers are suspended aggressively; the backend must hand typed commands to the extension and receive results reliably.
- **Decision:** Extension polls `GET /api/v1/browser/commands` on `chrome.alarms`/interval and posts results to `POST /api/v1/browser/commands/{id}/result`; command state and ordering live server-side in PostgreSQL. No WebSocket.
- **Alternatives considered:** WebSocket or long-lived push connection between extension and API.
- **Reason:** Survives MV3 suspension; server-held state allows resume across browser restart/worker termination; simpler extension lifecycle and auth; slightly slower command pickup is acceptable for form filling.
- **Consequences:** Polling adds some API load (rate-limited; 120/min command results per PDF; polling proposed 120/min); extension must handle out-of-order/duplicate results via `seq` and 409 responses; latency up to poll interval (proposed 1–3 s while active).
- **Revisit trigger:** measured UX latency unacceptable during form filling while MV3 constraints remain; consider push fallback only if it still survives suspension.

## ADR-005 — Rules decide eligibility

- **Status:** PDF baseline.
- **Context:** Eligibility determines whether a student can apply (or what is missing); wrong decisions can mislead students and waste effort. LLM outputs are non-deterministic.
- **Decision:** Eligibility and match scores are computed by **deterministic code/rules** from verified structured facts. Outcomes are `pass`, `fail`, or `unknown`; **unknown is never treated as pass**. The Eligibility/Matching agents are deterministic steps; LLMs may only help explain results from computed factors (never alter scores or verdicts).
- **Alternatives considered:** LLM decides eligibility / freetext reasoning.
- **Reason:** Testable, explainable, reproducible (input hash), auditable. The PDF explicitly rejects LLM-decided eligibility.
- **Consequences:** Rules need careful modeling (grade scales, language expiry, nationality, prerequisites) and table-driven tests; unknown data must surface as gaps rather than guesses; rule changes version assessments via `input_hash`/cycle revision.
- **Revisit trigger:** never hand decision authority to LLM; if rules engine complexity grows, improve rule representation/code, not model authority.

## ADR-006 — PostgreSQL full-text search; no vector DB or RAG

- **Status:** PDF baseline.
- **Context:** Students search the structured scholarship catalogue and the system needs explainable, evidence-backed facts. A vector store/RAG pipeline would add infrastructure and unverifiable retrieval in v1.
- **Decision:** PostgreSQL full-text search (plus indexed relational filters) for catalogue search. **No RAG and no vector database in v1.** AI prompts receive only selected structured records/claim quotes, not open-ended retrieval over a corpus.
- **Alternatives considered:** Vector database / embedding RAG.
- **Reason:** Structured scholarship data with claims is enough; avoids extra infrastructure/cost and reduces hallucination/unverifiable retrieval risk; PDF chose PostgreSQL search over vector DB.
- **Consequences:** Search is keyword/filter-driven, not semantic; the structured taxonomy and claims must be well modeled; if semantic search is added later it must not bypass evidence/verification.
- **Revisit trigger:** measured user search failure on catalogue only, with a concrete eval plan; any addition requires ADR and still keeps structured verification authoritative.

## ADR-007 — Shared catalogue, private applications

- **Status:** PDF baseline.
- **Context:** Scholarship discovery/verification is expensive and facts are global, while applications and documents are personal.
- **Decision:** `scholarships`, cycles, sources, claims, requirements, funding, fields, and taxonomy are a **shared catalogue** (no `user_id` PII) readable by students and written via `scholarships`/admin services. Student profiles, assessments, matches, applications, versions, approvals, submissions, browser connections, notifications, workflows are **user-owned** with `user_id NOT NULL`. Users never copy shared catalogue rows.
- **Alternatives considered:** Copy scholarship catalogue per user.
- **Reason:** No repeated research; single source of verified truth; caches and verification benefit everyone; ownership rules stay clean.
- **Consequences:** Verification/admin changes can affect many users; rule/revision changes must invalidate/void dependent assessments/approvals (via revision/events). RLS applies to owned tables only; shared catalogue writes restricted by role.
- **Revisit trigger:** multi-tenant private catalogues (e.g., enterprise) would need an explicit tenant/ownership design.

## ADR-008 — State machine orchestrator

- **Status:** PDF baseline.
- **Context:** Long-running AI work (discovery, verification, document extraction, drafting, browser planning) spans workers, retries, human review, and browser extensions. Free-running agents are unpredictable and hard to audit.
- **Decision:** A persisted workflow **state machine** in the `ai` module (workflows → tasks → agent steps) with shared Pydantic input/output envelopes, explicit tool/permission registration, budgets, logs, and human-review routing. Agents are functions inside the monolith; only the orchestrator decides next steps. **No agent can approve or submit.**
- **Alternatives considered:** Autonomous agent framework / free-running planning agents.
- **Reason:** Predictable permissions and resumption; each step is schema-validated, budgeted, logged, and retryable; killed workers/browser restarts resume from PostgreSQL state; testable with recorded LLM outputs.
- **Consequences:** Workflow definitions must be versioned and migrated carefully; state machine code must handle lease expiry/at-least-once delivery; less open-ended than autonomous agents by design.
- **Revisit trigger:** new workflow patterns may extend the state machines explicitly; never replace the deterministic permission/gate model.

## ADR-009 — Python + FastAPI backend

- **Status:** Proposed (project brief preference; aligns with PDF's Python/FastAPI stack).
- **Context:** The backend needs typed APIs, Pydantic schemas shared with AI structured outputs, SQLAlchemy ORM, Alembic migrations, and a mature async/HTTP ecosystem.
- **Decision:** Python with FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic. Same language for API, workers, agents, tests (pytest).
- **Alternatives considered:** Django/DRF, Flask, Node/TypeScript backend.
- **Reason:** Brief prefers Python/FastAPI; Pydantic schemas directly support agent contracts and FastAPI OpenAPI generation; SQLAlchemy/Alembic mature; Python LLM/parsing ecosystem.
- **Consequences:** Python performance/GIL is adequate for v1; heavy CPU/OCR/LLM work stays in workers; sync vs async DB access must be chosen consistently in Phase 2.
- **Revisit trigger:** measured API performance limits or team expertise change; modular boundaries keep a future adapter possible.

## ADR-010 — PostgreSQL primary datastore with RLS

- **Status:** PDF baseline (PostgreSQL); **Proposed** implementation details (composite ownership keys, RLS via `app.user_id`, separate app/migration roles).
- **Context:** The brief requires secure per-user data isolation even though v1 has one real user; data is relational with integrity constraints; full-text search is needed.
- **Decision:** PostgreSQL is the sole system of record. Owned tables have `user_id NOT NULL`, RLS policies using per-transaction `app.user_id`, composite FK ownership keys for child rows, and application-level scoping. The app DB role cannot `BYPASSRLS` and cannot update/delete append-only audit/log/version rows. Migrations use a separate privileged role.
- **Alternatives considered:** Application-only filtering; database-per-user; SQLite; document database.
- **Reason:** Strong constraints, transactions, JSONB rules/criteria, FTS, RLS defense in depth, mature backup/PITR. Multi-user-ready without schema rewrite.
- **Consequences:** RLS and composite FKs add migration/test complexity; background jobs must set `app.user_id`; system operations must iterate safely or use restricted roles; query plans need `user_id` indexes.
- **Revisit trigger:** RLS overhead at large scale; evaluate policies/perf but do not remove scoping.

## ADR-011 — Next.js + React + TypeScript frontend

- **Status:** PDF baseline (stack); Proposed details (Radix-based accessible components, generated types).
- **Context:** Dashboard-heavy product with 10 sections, forms, accessibility requirements, and typed API interactions.
- **Decision:** Next.js + React + TypeScript + Tailwind CSS + accessible Radix-based component patterns. Use generated TypeScript types from OpenAPI and shared browser command schemas. Clean minimal light theme first per PDF UI design.
- **Alternatives considered:** Vue/Nuxt, plain SPA with CRA/Vite, server-rendered templates.
- **Reason:** Mature ecosystem, typed UI, accessible primitives, strong dashboard patterns; matches PDF.
- **Consequences:** Generated types must stay in sync (CI drift check); no secrets in client bundles; server/client component boundaries require care; Next.js upgrades require maintenance.
- **Revisit trigger:** framework lifecycle/security or measured performance issues.

## ADR-012 — Independent Chrome MV3 extension

- **Status:** PDF baseline (extension MV3); brief requirement independent extension.
- **Context:** Applications are filled in the student's own browser on external scholarship portals; the platform must not store portal passwords, must respect CAPTCHA/OTP, and must never submit without approval.
- **Decision:** A standalone TypeScript **Chrome extension (Manifest V3)** with minimal permissions (`storage`, `alarms`, `scripting`; host access per portal; no `history`, `cookies`, `debugger`), typed command protocol (`inspect`, `fill`, `select`, `attach`, `next`, `readback`, `submit`), origin binding to the approved application destination, no LLM calls, no remote code, one-time short-lived download links for attachments. Server holds command/approval state.
- **Alternatives considered:** Headless browser automation on the server with portal credentials; bookmarklet; embedded webview; broad host permissions; remote code/LLM in extension.
- **Reason:** Student signs in themselves (A5); avoids storing portal passwords; matches portal terms/CAPTCHA constraints; least privilege and testability; survives MV3 suspension with polling and resumable state.
- **Consequences:** Dependent on portal UI stability; low-confidence/layout changes stop and require manual action; extension distribution/review is a separate release process; cannot automate CAPTCHA/OTP or forbidden portals.
- **Revisit trigger:** browser/extension platform changes; additional browsers would be separate adapters, not broaden permissions.

## ADR-013 — Immutable versions and hash-bound approval

- **Status:** PDF baseline.
- **Context:** Submitting an application is irreversible/high-impact. Approval must mean the student approved exactly what is sent, and any change must require re-approval.
- **Decision:** `application_versions` are immutable snapshots (DB trigger blocks UPDATE/DELETE) with SHA-256 hash over canonical answers + document checksums + declarations + destination. Each version has at most one live approval (partial unique) created only by the owner with fresh sign-in, matching hash, complete content, and personally ticked legal declarations; expires in 24 h; single-use; voided on any material change or readback mismatch. The extension reads the form back; server compares to the approved hash; submit only with a live unconsumed approval and matching readback. Submit is clicked once, never auto-retried; unclear result → `Submission Unconfirmed`.
- **Alternatives considered:** Mutable application drafts approved by status only; free-form natural-language approval; reusable approval tokens; auto-retry submission.
- **Reason:** Exact-content consent, non-repudiation/audit trail, prevention of unauthorized/changed submissions, unambiguous failure handling.
- **Consequences:** Students re-approve after edits/changes; hash canonicalization must be stable and tested; void propagation across profile/document/scholarship events must be reliable; readback depends on portal page accuracy.
- **Revisit trigger:** never weaken; hash algorithm/version changes require explicit migration/review.

## ADR-014 — Outbox and idempotent jobs

- **Status:** Proposed elaboration of PDF requirements (PDF requires modules communicate by events, resumability, idempotency).
- **Context:** State changes must reliably trigger async work (re-assessment, notifications, verification) without losing events or double-applying side effects under retries.
- **Decision:** In the same DB transaction as the state change, write an `outbox` row; a dispatcher publishes unpublished rows (`FOR UPDATE SKIP LOCKED`) to Celery/event handlers; all handlers use idempotency keys/natural unique constraints; retries are bounded with backoff; poison messages go to failed-job list/review. Task state is persisted in PostgreSQL with leases and a stale-task sweeper.
- **Alternatives considered:** Publishing to the queue inside the request before commit; relying on exactly-once delivery; DB polling without outbox separation.
- **Reason:** Atomic state+event; at-least-once safety; recoverable from crashes; duplicates prevented by constraints/checks.
- **Consequences:** Dispatcher is another background task; handlers must be written idempotently and tested; event payloads minimal IDs (consumers fetch scoped data).
- **Revisit trigger:** outbox volume high → partition/archival; not needed at v1.

## ADR-015 — One image, three process roles

- **Status:** PDF baseline (same codebase for API/worker/scheduler); **Proposed** queue names and scaling details.
- **Context:** Deployment should be simple for v1 but scalable by workload; API and workers must share contracts/code version.
- **Decision:** One monolith container image runs as `api`, `worker`, or `scheduler` (Beat exactly one replica). Workers route queues (`research`, `verification`, `documents`, `assessment`, `ai`, `notifications`, `maintenance`); scale worker replicas by queue on backlog. Web is a separate build. Playwright browser binaries, if needed for public JS pages, only in worker image variant.
- **Alternatives considered:** Separate API/worker images/versioning; one combined process; microservices.
- **Reason:** No API/worker version skew; single build pipeline; simple local Compose; independent scaling of roles.
- **Consequences:** Image may include worker-only optional tooling via build variants; scheduler must not be scaled; workers never serve HTTP.
- **Revisit trigger:** worker image size/runtime conflicts measured; can split build targets without becoming services.

## ADR-016 — Untrusted content and LLM consent, budgets, and tool isolation

- **Status:** PDF baseline (security/consent/AI rules); **Proposed** concrete details (envelope, tool registry, caching defaults).
- **Context:** Agents read hostile web pages and sensitive uploaded documents; prompt injection, data leakage, hallucination, and runaway cost are primary threats.
- **Decision:** Treat all fetched pages, search results, and extracted files as untrusted data, never instructions. Reading/extraction steps have **no side-effect tools**. Permissions/policy/schemas are enforced in code. Every LLM call runs through one provider adapter with per-user and per-day token/cost budgets, logging tokens/cost (redacted), page hashing/caching, timeout/backoff, and structured-output validation; invalid output retried at most twice then human review. Student documents go to an LLM provider only after explicit recorded consent. No agent can approve or submit.
- **Alternatives considered:** Agents with broad browser/HTTP/DB tools; default consent for all uploads; unrestricted LLM calls; multi-provider routing in v1.
- **Reason:** Reduces prompt-injection blast radius, protects privacy, caps cost, makes failures visible; aligns with PDF A4 and security table.
- **Consequences:** Workflow steps must be split into read/extract vs validated write phases; prompts cannot be debugged with raw content in logs; cache invalidation via hashes; consent UI/state needed.
- **Revisit trigger:** never relax; adding a new tool/provider requires threat model update and tests.

## ADR-017 — Safe fetch and document processing

- **Status:** PDF baseline (Playwright workers only for public JS pages, PDF text extraction first, OCR scans, malware scanning, SSRF protections); **Proposed** exact limits.
- **Context:** Workers fetch external official pages and parse user-uploaded files — both are attack surfaces.
- **Decision:** Safe-fetch adapter: HTTPS only, block private/link-local/metadata IPs, re-resolve/re-check on every redirect, cap redirects/size/time, egress allowlist in production, no credentials/cookies; Playwright only for public JS-rendered pages in workers. Uploads: allow-listed file types + magic bytes, size cap, malware scan before use, isolated parsers, PDF text extraction first then Tesseract OCR, no macros/executables, private storage + signed short-lived URLs. Inferred URLs/links in documents are never auto-fetched.
- **Alternatives considered:** Open arbitrary URL fetching; unrestricted uploads; always-OCR; browser workers logged into portals.
- **Reason:** Blocks SSRF, malware, parser abuse, and use of student portal credentials by workers; cheapest extraction path first.
- **Consequences:** Some pages won't render without JS (Playwright fallback in workers); some files unsupported (manual/student action); egress allowlist needs maintenance; exact size/time limits configurable and tested.
- **Revisit trigger:** new file types or JS fetch needs go through security review/threat model update.

## ADR-018 — Manual fallback and per-portal policy

- **Status:** PDF baseline (manual path for email/post/unsupported portals; pause for CAPTCHA/OTP/declarations; portal terms respected); **Proposed** `portal_policies` schema.
- **Context:** Many scholarship portals cannot or should not be automated; policies vary by portal and may change.
- **Decision:** Add `portal_policies(origin UNIQUE, policy allowed|manual_only|unknown, notes, reviewed_at)` with **default `unknown` → manual mode** for unlisted origins. Automation executes only when policy is `allowed` and the application destination binds to that HTTPS origin. Always manual for email/post/unsupported portals, CAPTCHA/OTP/identity checks/legal declarations, blocked attachment, changed layout/low confidence. Manual path still tracks deadlines/status and provides instructions.
- **Alternatives considered:** Automate all portals by default; no per-portal tracking; hardcoded portal list in extension.
- **Reason:** Safety/terms compliance; per-portal policy flag called for in PDF risk response but missing from PDF schema; server-side policy enables central review/change.
- **Consequences:** Default manual means more student effort until a portal is reviewed; adding policy table is a schema addition requiring approval; admins must review policies with audit trail.
- **Revisit trigger:** portal explicitly allows automation and is reviewed; add policy row (not code changes).

## ADR-019 — One LLM provider adapter; owner-supplied keys

- **Status:** PDF baseline (assumption A4).
- **Context:** v1 has one real user; the owner wants to control model/vendor choice and cost.
- **Decision:** One LLM provider behind an adapter (structured outputs, timeouts, retries, token/cost accounting); owner supplies the LLM API key and a web search API key (stored securely, never logged). Prompts/schemas are provider-agnostic enough to swap later; no multi-provider routing or platform-paid inference in v1.
- **Alternatives considered:** Multiple providers at launch; platform-provided keys with billing; local model.
- **Reason:** Scope/cost control; aligns with PDF assumption A4; adapter isolates provider specifics.
- **Consequences:** Provider outage pauses LLM workflows; changing provider requires adapter/config/test updates; keys are owner-managed secrets. Multi-user launch would need billing/key policy.
- **Revisit trigger:** multi-user public launch or provider change; define key management/billing/quotas and update privacy notices.

## ADR-020 — Proposed schema additions (approval required)

- **Status:** **Proposed — needs explicit approval.**
- **Context:** The PDF schema covers core tables but omits storage for several brief requirements: email verification/password reset tokens, per-portal automation policy flag, research interests, and possibly admin review-queue items.
- **Decision (proposed):**
  1. `one_time_tokens` (hashed, single-use, expiring) for email verification and password reset; `users.email_verified_at`/status values. — FR-AUTH-1/3.
  2. `portal_policies` (per-origin policy flag, default `unknown` → manual mode, reviewed_at/notes). — FR-BROWSER-6, PDF risk response.
  3. `student_profiles.research_interests` (text/text[]) — brief profile requirement.
  4. `admin_review_items` (or equivalent explicit review-queue storage if not represented by existing workflow/claim review states) — FR-ADMIN-1; final shape decided before Phase 5.
  5. Minor columns: `academic_records.is_current`, `document_versions.file_name`, `application_approvals.void_reason`, `agent_tasks.attempts/error`, `browser_connections.token_hash UNIQUE`; structured destination on `application_versions.destination`.
- **Alternatives considered:** Force requirements into existing columns/tables; leave requirements unmodeled; store policy in extension only.
- **Reason:** Minimal, additive, preserves every PDF table/column; avoids privacy/security corner cases around unmodeled tokens/policies.
- **Consequences:** Schema differs slightly from PDF table list (documented in [04 §7](04-database-design.md#7-proposed-schema-additions-beyond-the-pdf-table-list) and [12](12-risks-and-open-questions.md)); migrations include these from the start; user approval needed.
- **Revisit trigger:** approval decision in [12 §4](12-risks-and-open-questions.md).

---

## 2. Decision log process

- **Superseding:** a decision is never silently rewritten; add a new ADR that marks the old one `Superseded by ADR-XXX` with rationale.
- **Required before implementation:** each Proposed decision and assumption A1–A5 must be explicitly accepted/edited by the user; silence is not approval.
- **Per-PR ADRs:** implementation choices that are hard to reverse (e.g., sync vs async SQLAlchemy, token lifetime, review-queue schema) get an ADR in `docs/adr/` when accepted and are linked from the architecture docs.
- **Review cadence:** revisit the "Revisit trigger" column at each phase gate and after production measurements.
