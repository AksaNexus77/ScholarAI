# 10 — Development Roadmap and Testing Strategy

> **Status:** Phase 1 architecture baseline — draft for approval.
> **Primary reference:** PDF §10 (deployment), §12 (roadmap, 10 phases), §13 (testing); project brief (12-phase roadmap and testing expectations). Proposed sequencing details are marked **Proposed**.

## 1. Phase governance rules

These rules apply to every phase after approval:

1. **Phase gate:** each phase ends with a demo of the working increment and **waits for explicit go-ahead** before the next phase starts. Passing CI alone is not permission to continue.
2. **Definition of done:** a phase is done only when its own checks pass **and every earlier phase's tests still pass** (regression suite green) — PDF phase rule.
3. **No fake claims:** no test result is reported unless it was actually run; skipped/waived checks are listed explicitly with a reason and approver. Real scholarship portals are **never** submitted to by automated tests (PDF).
4. **Documentation-only Phase 1:** this pass only produces the architecture baseline; no application code, dependencies, scaffolding, or migrations are created until approval.
5. **Safety work is never deferred to "later hardening":** consent gate, RLS/ownership checks, hash-bound approval, no-auto-retry submit, and upload/SSRF protections are built in the phase where the capability first appears, then re-verified in Phase 12.
6. **Contract and migration discipline:** every phase updates OpenAPI/shared contracts, generated types, and migrations as needed; migrations are expand-only in release order.

## 2. PDF phases → 12-phase plan mapping

| 12-phase plan | PDF roadmap phase(s) (PDF §12) | Scope delta |
|---|---|---|
| **1. Architecture & foundation** | PDF 1 — Foundation | **1A Architecture baseline (this pass, docs only) → approval → 1B foundation bootstrap** (repo/scaffolding, Docker, CI, module rules, fake-portal prototype) |
| **2. Auth & profiles** | PDF 2 — Accounts and profiles | Includes email verification, password reset, export/deletion hooks, security settings from the brief |
| **3. Optional documents** | PDF 3 — Documents | Includes consent gate and minimal LLM adapter |
| **4. Discovery** | PDF 4 — Discovery and verification (**split part A**) | Research + candidate capture/dedup/snapshots; no verified facts yet |
| **5. Verification** | PDF 4 — Discovery and verification (**split part B**) | Claims/quotes, official-source checks, funding/deadline rules, conflicts review |
| **6. Eligibility & matching** | PDF 5 — Eligibility and matching | Rules, scores, reasons, missing items, re-evaluation |
| **7. AI orchestration & agents** | PDF 6 — AI orchestration | Unify all 10 agents, budgets, traces, resumability |
| **8. Dashboard & notifications** | PDF 7 — Dashboard and notifications | All 10 sections, reminders, accessibility |
| **9. Chrome Extension** | PDF 8 — Extension | Pairing, commands, filling on fake portal, revocation |
| **10. Application preparation & approval** | PDF 9 — Preparation and approval | Drafts, versions, readback review, hash approval, void rules |
| **11. Submission verification & release** | PDF 10 — Submission and release (**split part A**) | Submit grant, receipts, unconfirmed handling, tracking, deploy pipeline |
| **12. Testing, security & deployment hardening** | PDF 10 — Submission and release (**split part B**) | Full security/accessibility/load tests, backup/restore drills, launch gate |

The split of PDF phase 4 into Discovery (4) + Verification (5), and PDF phase 10 into Submission (11) + Hardening (12), keeps each increment demoable and testable while preserving every PDF deliverable.

**Current status:** Phase 1A (this architecture baseline) is complete pending approval. Phase 1B and all later phases are **not started**.

## 3. Phase dependency graph

```mermaid
flowchart TD
  P1["1. Architecture and foundation"] --> P2["2. Auth and profiles"]
  P2 --> P3["3. Optional documents"]
  P2 --> P4["4. Discovery"]
  P3 --> P6["6. Eligibility and matching"]
  P4 --> P5["5. Verification"]
  P5 --> P6
  P3 --> P7["7. AI orchestration and agents"]
  P6 --> P7
  P6 --> P8["8. Dashboard and notifications"]
  P7 --> P8
  P8 --> P9["9. Chrome Extension"]
  P7 --> P10["10. Application preparation and approval"]
  P6 --> P10
  P9 --> P10
  P10 --> P11["11. Submission verification and release"]
  P11 --> P12["12. Testing, security and deployment hardening"]
```

- Phase 1B foundation work precedes feature work; 4 can start once auth/profiles exist even while 3 is in progress.
- Phases 11 and 12 are sequential: hardening and launch gate follow the submission flow, and 12 must include **all** regression suites from 1–11.

## 4. Phase-by-phase plan

For each phase: **Features → Tests / verification → Done when → Demo + go-ahead**. Requirement IDs refer to [01 — Project overview §4](01-project-overview.md#4-functional-requirements).

### Phase 1 — Architecture & foundation

**1A — Architecture & planning (this pass, complete pending approval):**
- Deliver 12 architecture docs + index + updated README + reference PDF; validate Mermaid; commit and push to the repository.
- **No implementation.** **Exit:** user approves architecture, assumptions A1–A5, proposed schema additions, and open decisions in [12](12-risks-and-open-questions.md).

**1B — Foundation bootstrap (after approval):**
- Monorepo skeleton per [09 — Project structure](09-project-structure.md): `apps/web`, `apps/api` package with 11 module skeletons and `public.py` contracts, `workers/`, `apps/chrome-extension` skeleton, `packages/shared-contracts`, `tests/fake_portal` skeleton, `scripts`, `infrastructure`, `.github/workflows`.
- Dockerfiles + `docker-compose.yml` bringing up web, API, worker, scheduler, PostgreSQL, Redis, local file storage; validated env config and `.env.example` (no secrets).
- CI: lint, types, unit test harness, `import-linter` module boundary rules, migration check harness, contract generation/drift check, build/smoke.
- Minimal fake-portal filling prototype (page with a form fields fixture) and extension skeleton proving the MV3 toolchain and typed command contract only — **no real portal access**.
- **Tests / verification (PDF):** lint, boundary checks, stack smoke test, clean-clone startup.
- **Done when:** `docker compose up` starts the whole stack from a clean clone after configuration; CI is green including module-boundary and smoke checks; fake-portal prototype loads and communicates with the API (stub command) without errors; Phase 1A docs approved.
- **Demo:** clean-clone startup + CI/boundary demo.

### Phase 2 — Auth & profiles

**Features:** registration, email verification, login/logout, rotating server-side sessions, CSRF, logout/revocation, password reset, optional TOTP, roles/least privilege, fresh re-auth, active sessions view; self-service data export/account deletion scaffolding (full lifecycle may be completed with all data-bearing phases); student profile, academic records (with grade ≤ scale; multi-scale handling stored without conversion), language qualifications (scores, dates, expiry status), skills, experiences (work/internship/project/leadership/volunteer/publication/award/other), searchable 4-level academic field taxonomy with seed list, multi-select preferred fields + custom text.
**Requirements:** FR-AUTH-1…6, FR-PROFILE-1…5, FR-FIELDS-1…4.
**Tests / verification (PDF):** unit (hashing, validation, taxonomy invariants, preference constraints), API, two-user isolation (`404` cross-user, RLS), CSRF/session rotation/revocation, rate limits (login 5/min), auth flows with email provider fake, field taxonomy search, preferred-fields atomic update.
**Done when:** two users cannot see each other's data through any endpoint or RLS bypass attempt; a student can register, verify (test provider), sign in, complete profile/records/languages/skills/experiences and select preferred fields with zero documents; login/logout/rotation/CSRF/rate limits tested; unit/API/isolation green.
**Demo:** full account + profile + preferred-fields journey with two-user isolation demo.

### Phase 3 — Optional documents

**Features:** optional uploads (16 categories), versioning/replacement/history, soft delete, metadata + expiry, scan state machine, validation (allow-list MIME/magic bytes/size), malware scan adapter, isolated text extraction (PDF text extraction first, Tesseract OCR for scans), malware scan orchestration, signed short-lived download URLs, storage local-folder adapter (dev) / S3-compatible adapter; minimal LLM adapter configured (PDF: arrives here) with per-student **consent gate** for sending document text to LLM; extraction proposals `pending_review`/`needs_verification` returned for student confirmation; two-axis need×state derivation; events triggering assessment re-check (pipeline hook; full assessment in Phase 6).
**Requirements:** FR-DOC-1…7, FR-AI-3 (consent/budget foundation).
**Tests / verification:** file validation (bad types/sizes/magic mismatch/infected), versioning/delete/ownership, signed URL expiry, OCR/text extraction on fixtures, no-consent path (`skipped_no_consent`), consent path with recorded-LLM-output fake, extraction low-confidence → pending review, events/outbox.
**Done when:** profile and platform remain fully usable with **zero documents**; bad files are rejected safely with correct `413/415/422`; clean versions upload/version/delete with correct states; OCR/extraction runs isolated; no document text reaches an LLM without recorded consent; tests green.
**Demo:** optional upload/version/delete + consent-gated extraction + zero-document usability.

### Phase 4 — Discovery

**Features:** Research Agent, web search API adapter, safe-fetch adapter (SSRF protections, snapshots, content hash, time/size limits), discovery workflow trigger (`POST /workflows/discovery`) with budgets, candidate source capture/dedup, primary-scope rules (Master's only; non-fully-funded excluded), field/country query scoping without changing proposed/selected fields; workflow/task persistence foundation (`agent_workflows`, `agent_tasks`, `agent_logs`) with state machine; admin job visibility foundations.
**Requirements:** FR-SCH-1 (discovery), parts of FR-SCH-2/3, FR-AI-1/2 subset.
**Tests / verification (PDF):** saved-page/fetch fixtures, SSRF cases (private IP, redirect to private, metadata IP, oversized/slow), Master's/non-fully-funded exclusions, dedup, budget stop, workflow retry/backoff, prompt-injection attempts in pages do not alter behavior; candidate-only (nothing marked Verified).
**Done when:** a discovery run for preferred fields produces deduplicated official-source candidates with stored snapshots/content hashes; no unverified candidate is shown as Verified; SSRF/size/time protections pass; workflow/task state is persisted and resumable for non-LLM steps.
**Demo:** discovery workflow on fixtures yielding candidates; SSRF/injection test results.

### Phase 5 — Verification

**Features:** Verification Agent, official-domain allowlist, claims with verbatim quotes (`scholarship_claims`), sources/snapshots, rejection when quote not on page, structured requirements (eligibility, nationality, language, documents), funding rows + A1 rule, deadline with source time zone (missing tz → warning + early UTC+14), scholarship cycles/intakes, programme prerequisites + application-fee policy metadata (never auto-pay), `Apply manually` path metadata for email/post/unsupported portals, referee-request tracking hooks, verification workflow, `POST /admin/cycles/{id}/verify`, conflict/low-confidence admin review queue, publication rules (no Verified without evidence/date), deadline notification hooks, source re-check scheduling hooks.
**Requirements:** FR-SCH-2…6, FR-VER-1…3, FR-ADMIN-1 (review queue).
**Tests / verification (PDF):** quote-not-found rejection; non-official domain cannot verify; `verified_fully_funded` only with A1 claims (full tuition + living support) from official domain for current cycle; missing A1 → `funding_needs_verification`; missing timezone warning + UTC+14; conflict → review queue; admin resolution audited; injection-page cases; verification retry twice → review.
**Done when:** no cycle can display "Verified Fully Funded" without stored A1 evidence + official domain + verified date; quote validation and conflict review work; deadline timezone behavior and funding statuses match [04 §3.1](04-database-design.md#31-funding-status-scholarship_cyclesfunding_status); tests green.
**Demo:** verify a fixture cycle from official page → claims/quotes/evidence → conflict case routed to admin review.

### Phase 6 — Eligibility & matching

**Features:** deterministic Eligibility Agent/rules engine (`pass`/`fail`/`unknown`; unknown never pass; grade scale incomparability → unknown), requirement/rule engine for eligibility/nationality/language/documents, assessment `input_hash`, missing items/gaps with what/why/how, Matching Agent/rules (score, reasons, preferred fields considered, field suggestions as data only, never mutates preferences), match queries (`GET /matches`, `GET /assessments/{id}`), assessment refresh workflows from profile/document/cycle events, notification event generation for gaps, dashboard-ready missing-item data.
**Requirements:** FR-ELIG-1/2, FR-MATCH-1/2, FR-FIELDS-3.
**Tests / verification (PDF):** table-driven eligibility cases (pass/fail/unknown, multiple grade scales, expired language test, missing docs, nationality rules), deterministic repeatability (same input hash → same result), stale input detection after profile/doc/cycle change, matching score/reasons, preference immutability assertions, gap explanations.
**Done when:** reference case tables all pass; unknown never counted as pass; matching never modifies preferences; re-evaluation occurs after relevant events; missing items always include what/why/how.
**Demo:** run assessment/matches for reference cases including unknown and missing document flows.

### Phase 7 — AI orchestration & agents

**Features:** complete persisted workflow state machine for all workflows (discovery, verification, document processing, assessment refresh, application preparation, browser preparation); all 10 agents registered with shared input/output envelope; schema validation/evidence checks; invalid output retried twice then human review; network backoff; per-user/per-day budgets; token/cost logging; page hashing/caching; consent gate enforced across document/extraction workflows; prompt-injection isolation; reading-step no-side-effect-tools; admin review routing for failed tasks; workflow status/usage endpoints; model provider adapter complete (one provider); no RAG/vector DB; ensure agents have no approval/submit path.
**Requirements:** FR-AI-1…3, FR-ADMIN-1.
**Tests / verification (PDF):** fixed cases with recorded replies per agent (valid, invalid ×2 → review, budget exhausted, prompt injection, quote-not-on-page, conflict); provider/network error backoff; killed worker resumes with same idempotency key without duplicates; outbox redelivery idempotent; no agent can call approvals/consumption/submit; separate paid live-model smoke run (explicit, non-CI) documented with cost.
**Done when:** all fixed workflow cases pass; a killed job resumes without duplicate claims/notifications/commands; invalid outputs reach human review after 2 retries; budgets/logs accurate; no agent has approve/submit authority.
**Demo:** record a workflow through success, invalid-output → review, and kill/resume.

### Phase 8 — Dashboard & notifications

**Features:** all 10 dashboard sections (Overview, Scholarship Discovery, Application Management, Notifications, My Profile, My Documents, Preferred Academic Fields, Browser Connection, AI Agent Activity, Settings and Security); notification centre with 7 kinds, read/unread, dedupe, deep links, what/why/how text; deadline reminders (30/14/7/3/1 days via Beat sweep); all status labels; accessible responsive UI (light theme first, `#2563EB` primary, orange only main action, Plus Jakarta Sans, keyboard focus visible, ≥44 px targets, contrast ≥4.5:1); loading/empty/error states; generated API types; status text labels everywhere.
**Requirements:** FR-NOTIF-1, FR-UI-1/2, FR-ADMIN-1 (ops views as applicable).
**Tests / verification (PDF):** component/feature tests (Vitest + RTL), browser e2e core journey on phone and desktop viewports, accessibility checks (axe/keyboard), notification dedupe/read/deep-link, deadline reminder timing logic, unread counts, no colour-only statuses.
**Done when:** core journey (register → profile → optional docs → discovery/match → notification → review screens) works on phone and desktop; accessibility checks pass; notification dedupe/read tests pass; all 10 sections present with real data endpoints; prior regression suites green.
**Demo:** end-to-end dashboard walk-through desktop + mobile with accessibility check output.

### Phase 9 — Chrome Extension

**Features:** MV3 extension (permissions `storage`, `alarms`, `scripting`; no history/cookies/debugger; no LLM/remote code); popup pairing-code entry, connection status, revoke; background polling via alarms + server-held commands; typed command protocol (`inspect`, `fill`, `select`, `attach`, `next`, `readback`, `submit` — submit only executes with valid server grant); content scripts on bound HTTPS origin only; origin guard; low-confidence/changed-layout stop and show field; CAPTCHA/OTP/declaration/login pause + notify; one-time short-lived attachment download links with manual-attach fallback; per-portal policy enforcement (default `unknown` → manual); command expiry; revocation; resumable after service-worker suspension/browser restart; `GET/POST` browser endpoints and pairing endpoints.
**Requirements:** FR-BROWSER-1…6.
**Tests / verification (PDF):** fake portal (multi-page, uploads, CAPTCHA pause, changed layout, lost response); unit tests for guards/commands; pairing code expiry/replay; token scope (non-browser endpoints 401); revoked token 401; origin mismatch blocked; extension restart/browser close behavior; command order/duplicate reporting 409; low-confidence stop; no auto-submit without backend grant; extension CSP/permissions check.
**Done when:** extension fills the fake portal end-to-end and fill survives browser restart; no command runs off-origin or without a grant; pairing/rejection/revocation tests pass; adoption of typed command contracts verified by drift check.
**Demo:** pair extension → fill fake portal → restart browser → resume with server state → revoke connection.

### Phase 10 — Application preparation & approval

**Features:** application lifecycle state machine (12 statuses; student-entered Under Review/Accepted/Rejected endpoints); application preparation workflow with Application Agent drafting from **confirmed facts only** (gaps → questions; no fabricated grades/scores/achievements/signatures/declarations) and draft documents; immutable version creation (`number`, canonical SHA-256 hash over answers/declarations/document checksums/destination; DB triggers block update/delete); version review UI showing every field, document, declaration, destination, hash; personally ticked legal declarations; **Approve & Apply** requiring fresh re-auth, complete latest version, hash match, no live approval; 24 h expiry; single-use; single live approval partial unique index; approval void on material changes (new version, profile fact, doc replace/delete/expire, scholarship rule revision, destination/policy change, readback mismatch); manual-apply path and tracking for email/post/unsupported portals; prerequisite/referee-request/fee (never auto-paid) metadata surfacing in prep; notifications ready-for-approval.
**Requirements:** FR-APP-1…7, FR-BROWSER-5/6 dependencies, FR-PROFILE/FR-DOC events.
**Tests / verification (PDF):** state transition tests (all legal/illegal transitions), hash canonicalization and sensitivity tests, approval single-use/expiry/one-live, material change void tests across each dependency type, readback mismatch void, legal declaration cannot be AI/agent-set, missing requirement blocks `Ready for Review`, fee never paid automatically, agent cannot call approval endpoints.
**Done when:** state/hash tests all pass; any material change voids approval; a version is immutable and hash-stable; only the student with fresh sign-in can approve the exact version; manual path exists for unsupported portals; Agent Application cannot produce declarations/signatures or unconfirmed facts.
**Demo:** draft → version → student edits → review → approve → material change voids approval → re-approve.

### Phase 11 — Submission verification & release

**Features:** submit grant (server checks live approval, expiry, unconsumed, version hash, readback match, portal policy allowed); extension clicks submit once; confirmation recognition rules + receipt storage (`submission_records`, `reference`, `receipt_key`); unclear/interrupted/lost response → `Submission Unconfirmed` (never auto-retried); Tracking Agent status updates; student-entered Under Review/Accepted/Rejected; receipt/status notifications; deadline expiry sweep (30/14/7/3/1 days); production deployment pipeline (images, proxy config, migration job expand→contract, release/rollback procedures), staging deploy + smoke; admin jobs/retry (never submit), portal policy admin endpoints, audit coverage.
**Requirements:** FR-APP-5/6, FR-AI-1/2 (Browser/Tracking agents), FR-SCH-5, FR-BROWSER-3/4, FR-AUDIT-1.
**Tests / verification (PDF):** end-to-end fake portal (fill/attach/readback/submit/receipt), lost response after click → `Submission Unconfirmed`, confirmed result → `Submitted` + receipt, no auto-retry on any failure path, expired approval/readback mismatch/voided approval cannot obtain submit grant, double-report 409, student status updates, deadline sweep notifications, migration test + release smoke on staging, audit completeness for approval/submission.
**Done when:** no false success — `Submitted` requires recognised confirmation; all unclear paths show `Submission Unconfirmed`; submit is never automatically retried; e2e fake portal passes; staging release + release/rollback/migration procedures exercised; prior suites green.
**Demo:** full application → approval → extension submit on fake portal, including lost-response → Unconfirmed scenario; staging deployment smoke.

### Phase 12 — Testing, security & deployment hardening (launch gate)

**Features / activities:** full security test pass (two-user isolation across all endpoints, auth/session/CSRF/rate limits, upload corpus, SSRF corpus, prompt-injection corpus, approval replay/expiry/void/readback mismatch, extension token theft/revocation/origin abuse, admin restrictions, secret/log redaction); dependency/secret scanning and vulnerability triage; backup/restore drill and deletion-replay verification (RPO ≤ 15 min, RTO ≤ 4 h, deleted data leaves backups ≤ 30 days); load/latency check at v1 scale and queue backlog scaling exercise; cost/budget alert check; accessibility audit of all 10 sections; extension packaging/distribution and permissions review; privacy notice/terms/DPA review (legal), incident response runbooks, monitoring/alerts wired and tested; data export + account deletion end-to-end; production hardening (TLS, secret manager, least-privilege DB roles, network egress, Sentry scrubbing, OTel); final documentation/ADR sync.
**Requirements:** NFRs in [01 §6](01-project-overview.md#6-non-functional-requirements), security/privacy in [07](07-security-and-privacy.md), deployment in [08](08-deployment-architecture.md).
**Tests / verification:** full regression suite from Phases 1–11 plus dedicated security suite, restore drill with measured RPO/RTO, load/backlog test, accessibility audit, alert fire-drill, export/delete test, deployment rollback test. No waivers without explicit owner sign-off and documented residual risk.
**Done when:** all automated suites pass (or approved waivers documented); restore drill measured within RPO/RTO and deletion replay verified; security findings resolved or explicitly accepted; accessibility/load/cost checks meet targets; runbooks/notices/distribution ready; **owner approves production launch**.
**Demo:** launch-readiness review with test evidence, restore-drill results, security report, and production smoke.

## 5. Cross-phase testing strategy (PDF §13)

| Level | Scope | Tooling (PDF / proposed) | Runs in | Required examples |
|---|---|---|---|---|
| **Unit** | Pure domain rules, deadline/timezone logic, hashing, state transitions, schema validation | pytest (backend), Vitest (web + extension) | Every PR | Grade-scale rules, deadline UTC+14, approval hash sensitivity, agent schema checks |
| **Integration** | Repositories against real PostgreSQL + Redis; constraints, RLS, migrations, outbox, task retries | pytest + service containers | Every PR / nightly | Composite ownership FKs, RLS policies, partial unique live approval, migration empty/previous |
| **API / contract** | Request/response schemas, permissions, error shapes, generated types current | pytest + FastAPI tests + schema drift check + OpenAPI/TS generator | Every PR | `404` cross-user, CSRF 403, 422 problem details, command enum drift |
| **AI workflows** | Fixed workflow cases with recorded model replies; invalid output, quote rejection, injection, budgets; separate paid live run | Fake LLM adapter + fixtures; live suite opt-in only | PR (fixed) / manual (live) | Invalid output ×2 → review, killed job resumes, no duplicate side effects |
| **Extension / E2E** | Real web + extension against **fake portal**: multi-page, upload, CAPTCHA pause, changed layout, lost response; web journeys responsive + accessibility | Playwright, Vitest/RTL, axe (proposed) | PR/nightly before phases 9–11 gates | Fill survives restart, readback mismatch voids approval, submit unconfirmed |
| **Security** | Isolation, auth/session/CSRF, upload/malware, SSRF, approval replay, token theft/revocation, prompt injection, secret redaction | pytest security suite + scanners (proposed) | Every phase gate + Phase 12 | Two-user suite on every owned resource; approval cannot be reused; injected page cannot approve |

**Test data and fixtures:**

- Deterministic synthetic student profiles (two users: A and B), grade scales, language tests/expiry dates, document fixtures (valid PDF/PNG/JPEG + malicious samples), official-page snapshot fixtures, LLM recorded outputs, fake portal pages (normal, upload, CAPTCHA, layout-changed, slow/lost submit).
- Seed script for taxonomy (4 levels, covering the required fields list) and fake data; never real documents or portal credentials.
- AI live tests use a separate marker, explicit opt-in, small prompts, and log cost; they are never required for default CI green.

**Always-tested safety invariants (from earlier phases onward):**

- Another user's record returns `404`; cross-user tests exist for every owned table/endpoint.
- `unknown` eligibility never becomes `pass`; non-fully-funded/non-Master's excluded from primary results; Needs Verification labelled and never counted verified.
- No `verified_fully_funded` without A1 evidence + official source + date for the current cycle.
- Approval binds exact immutable version hash; single-use; one live; expires ≤ 24 h; fresh sign-in; material change/readback mismatch voids.
- Submit never auto-retried; unclear result → `Submission Unconfirmed`.
- Documents remain optional; zero-document profile usable.
- No document text to LLM provider without recorded consent; no AI preference mutation; no agent approve/submit.
- No real portal is submitted to in automated tests.

## 6. CI gates and phase sign-off checklist

**CI gates (every PR):** lint/format, backend + frontend + extension type checks, unit tests, integration tests with PostgreSQL/Redis, API contract drift check, import-linter module boundaries, migration test on empty DB, secret + dependency scans, build checks. Heavier suites (fake-portal E2E, AI fixed full suite, security full suite) run on PR or nightly as configured and **must be green at phase gates**.

**Phase gate checklist (demo review):**

- [ ] Scope delivered matches the phase table; deferred items explicitly listed and approved.
- [ ] Phase-specific tests written and passing; all earlier phase tests passing (full regression).
- [ ] Safety invariants relevant to the phase verified with links to actual test output.
- [ ] Documentation, OpenAPI/contracts, ADRs, diagrams updated; Mermaid blocks validated.
- [ ] No secrets committed; `.env.example` current; migrations expand-only and tested.
- [ ] Demo performed live/screen-recorded with actual commands/results.
- [ ] Owner questions/decisions for the next phase captured in [12](12-risks-and-open-questions.md); **explicit go-ahead received** before starting the next phase.

## 7. Immediate next step (after this Phase 1 baseline)

1. User reviews this baseline and the approval checklist in [docs/architecture/README.md](README.md) and [12 — Risks and open questions](12-risks-and-open-questions.md), including assumptions A1–A5 and proposed schema additions (`one_time_tokens`, `portal_policies`, `research_interests`, etc.).
2. If approved, start **Phase 1B Foundation bootstrap** (repo/Docker/CI/module boundaries/fake-portal prototype) and demo it before Phase 2 (Auth & profiles).
3. If changes are requested, update the affected architecture docs first and re-approve before writing any code.
