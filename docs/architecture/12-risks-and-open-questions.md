# 12 — Risks, Conflicts, and Open Questions

> **Status:** Phase 1 baseline — **draft for approval**.
> **Purpose:** Record every gap/conflict found between the project brief, the reference PDF, and the existing repository; list assumptions and decisions needing user approval; track risks with mitigations. Nothing here is silently resolved.

## 1. Baseline provenance and repository findings

| Item | Finding |
|---|---|
| Existing project folder | Only `Scholarship Platform Architecture and Technical Design.pdf` existed before this phase; no code, README, git repository, or docs were present in the project directory. |
| Primary reference | `Scholarship Platform Architecture and Technical Design.pdf` — 20 pages, 7 Mermaid diagrams, metadata title "Scholarship Platform: Architecture and Technical Design", author/creator "Claude Docs", date 25 December 2026, status **"Draft for approval"**. |
| Target GitHub repo | `https://github.com/AksaNexus77/ScholarAI` (public, default branch `main`); before sync it contained only a 2-line `README.md` ("# ScholarAI" + brief description) on an initial commit. |
| Phase 1 deliverable | 12 architecture docs + `docs/architecture/README.md`, updated root `README.md`, and reference PDF under `docs/reference/` — **documentation only**. No application code/config/migrations were created. |
| PDF assumptions | **A1–A5** (see §2) are stated in the PDF and require approval like the rest of the baseline. |
| PDF status/date | PDF is itself a draft for approval; this baseline treats it as the primary reference and marks every deviation/addition as **Proposed**. |

**Conflict resolution rule used in this baseline:** adopt the PDF as the primary architecture baseline; where the brief asks for something the PDF does not specify (or specifies differently), keep the PDF's core model and add a clearly marked **Proposed** elaboration, recorded below for approval. No PDF table, module, agent, status rule, or approval rule was removed.

## 2. Assumptions requiring approval (from PDF)

| ID | Assumption | What approval means | If rejected / changed |
|---|---|---|---|
| **A1** | "Fully funded" = **official evidence of full tuition + living support**; other benefits (e.g., travel, insurance) are recorded but not required. | `Verified Fully Funded` requires A1 evidence from an official domain for the current cycle. | Funding status rules/claims/tests and matching labels change. |
| **A2** | v1 has **one real user** (the owner), but every owned record is already **user-scoped** (`user_id NOT NULL`, RLS, composite ownership keys). | Build for multi-user foundation without multi-user launch features. | If true multi-user at launch: enable onboarding/quotas/billing/ops hardening (schema already supports it). |
| **A3** | Interface is **English only**; users are **adults** (18+). | No localization/age-gating in v1. | Add i18n, minor consent/guardian rules, age gating. |
| **A4** | **One LLM provider** behind an adapter; the **owner supplies LLM API key + web search API key**. | User manages keys/cost; platform stores them securely. | If platform-provided keys: add billing/quotas, key management, abuse controls, provider DPAs. |
| **A5** | Portal accounts are created and signed into **by the student**; the platform **never stores portal passwords**. | Extension operates in the student's own browser session; manual sign-in always. | Storing portal credentials would materially change security model — not recommended. |

## 3. Conflicts and gaps found (with disposition)

### 3.1 Structural conflicts between brief and PDF

| ID | Conflict / gap | Brief says | PDF says | Disposition in this baseline | Needs approval? |
|---|---|---|---|---|---|
| **C-01** | **Module count/names** | Lists **17 modules**: Authentication, User Management, Student Profiles, Academic Records, Preferred Academic Fields, Documents, Scholarship Discovery, Scholarship Verification, Eligibility Assessment, Scholarship Matching, Application Management, Application Approval, Browser Connections, Notifications, AI Orchestration, Administration, Audit Logs | Consolidates into **11 modules** (`identity`, `profiles`, `documents`, `scholarships`, `assessment`, `applications`, `browser`, `notifications`, `ai`, `audit`, `admin`) | Adopt 11-module monolith; map all 17 capabilities with no functional loss (mapping in [02 §4.2](02-system-architecture.md#42-modules-ownership-dependencies-and-prompt-mapping) / [01](01-project-overview.md)): Auth + User Mgmt → `identity`; Profiles + Academic Records + Preferred Fields → `profiles`; Discovery + Verification → `scholarships`; Eligibility + Matching → `assessment`; Application Mgmt + Approval → `applications`. | Approve mapping (Recommended) |
| **C-02** | **Document status model** | Flat statuses: uploaded, pending review, verified, missing, expired (as listed in brief) | Two-axis requirement model: **Need** = required/optional; **State** = available/missing/needs verification/pending review/expired; new upload triggers recheck | Adopt PDF **two-axis** model; UI may show one combined status badge derived from the pair. PDF's model is more expressive and avoids conflating requirements with file states. See [04 §3.2](04-database-design.md#32-document-requirement-status-two-axes). | Approve (Recommended) |
| **C-03** | **Phase count/names** | **12 phases**: 1 Architecture & foundation, 2 Auth & profiles, 3 Optional docs, 4 Discovery, 5 Verification, 6 Eligibility & matching, 7 AI orchestration & agents, 8 Dashboard & notifications, 9 Chrome Extension, 10 Application prep & approval, 11 Submission verification, 12 Testing/security/deploy | **10 phases**: Foundation; Accounts & profiles; Documents; Discovery & verification; Eligibility & matching; AI orchestration; Dashboard & notifications; Extension; Preparation & approval; Submission & release | Adopt the 12-phase plan (brief) and map PDF phases 1:1 except split PDF 4 → Phases 4+5 and split PDF 10 → Phases 11+12. PDF gate rule (demo + go-ahead + all earlier tests pass) applies. Full mapping in [10 §2](10-development-roadmap.md#2-pdf-phases--12-phase-plan-mapping). | Approve mapping |
| **C-04** | **Phase 1 scope** | "Architecture & foundation" | Foundation phase includes repo, Docker, CI, module rules, fake-portal prototype | Brief + task restriction forbid code in this pass, so Phase 1 is split: **1A Architecture & planning (done, docs only)** → approval → **1B Foundation bootstrap**. | Approve split |

### 3.2 Under-specified requirements / missing schema elements

| ID | Gap | Requirement source | Proposed addition / disposition | Needs approval? |
|---|---|---|---|---|
| **G-01** | **Email verification and password reset** flows (tokens, endpoints, email delivery) have no table or endpoint in the PDF. | Brief Auth/User Mgmt; security baseline | Add **`one_time_tokens`** table (`purpose ∈ email_verification/password_reset`, `token_hash`, `expires_at`, `consumed_at`) + `users.email_verified_at`/status; endpoints under `/auth/*` in [05 §2.1](05-api-design.md#21-authentication-identity); email provider abstraction. | **Yes** (schema + provider) |
| **G-02** | **Per-portal automation policy flag** is required by PDF risk response ("manual mode when automation is forbidden or unclear") but PDF schema has no table/column. | PDF risk table / brief browser rules | Add **`portal_policies`** (`origin UNIQUE`, `policy ∈ allowed/manual_only/unknown`, `notes`, `reviewed_at`). **Default for unknown origins: `unknown` → manual mode.** Admin-managed endpoints. | **Yes** |
| **G-03** | **Research interests** listed in profile brief but no column in PDF `student_profiles`. | Brief profile fields | Add **`student_profiles.research_interests`** (text, optional; array if structured needed); editable in My Profile. | **Yes** |
| **G-04** | **Account export and deletion** are required for privacy/security but PDF only states "export and delete on request". Exact endpoints/forms/backup behavior need definition. | Brief privacy requirements + PDF privacy | `/me/export` (JSON/ZIP, fresh sign-in) and `DELETE /me` (fresh sign-in, confirmation, session/extension revocation, personal rows/files purge, audit retained de-identified, backups ≤ 30 days). | **Yes** (proposed defaults) |
| **G-05** | **Admin review-queue storage** is referenced (`GET /admin/review-queue`) but PDF schema has no dedicated table. | Brief Admin; PDF review queue | Proposed **`admin_review_items`** table (or explicit workflow/claim review state); decide exact shape before Phase 5. [09/10] flag it as open. | **Yes** |
| **G-06** | **Referee requests tracking** ("record the request, not the letter") has no PDF storage model. | PDF added requirement | Model as application checklist/info items + notification/reminders (e.g., `application_fields` key or a proposed later table); no letters generated. Exact UX/table deferred to Phase 10 design; does not block baseline. | **Yes** (scope confirmation) |
| **G-07** | **Primary results filtering rule** not written as a single rule in PDF: brief says exclude non-Master's and non-fully-funded from primary results and that uncertain funding = **Needs Verification**. | Brief scope + PDF funding statuses | Adopt: default discovery/matching queries filter `degree_level = 'masters'` and exclude `not_fully_funded`, `source_unavailable`, `deadline_expired`; `verified_fully_funded` shown as verified; `funding_needs_verification` may appear **only** with explicit "Needs Verification" label and never counts as verified. Explicit filter can reveal excluded states for transparency. | Confirm |
| **G-08** | **Extension origin binding destination** referenced by approval rules but PDF lists only `application_versions.destination` without structure. | PDF approval rule 3 + browser rules | Structured `destination` JSONB `{origin, apply_url, portal_name, policy}` included in version hash; HTTPS origin checked on every command. | **Yes** (shape detail) |
| **G-09** | **`portal_policies` vs `portal_connections` naming / default policy**: PDF wording could imply manual-only default for all unlisted portals. | PDF risk response | Resolve explicitly: default `unknown` (manual mode) until admin marks a portal `allowed`; `manual_only` only for reviewed forbidden portals. | **Yes** |
| **G-10** | **Email verification required status & existing README/account provisioning**: PDF A2 single user, brief registration; who creates admin account? | Brief + PDF | Proposed: registration creates student in `pending_verification`; one admin bootstrapped via seed/ops script (not public self-registration); admin endpoints require admin role. | **Yes** (admin bootstrap) |
| **G-11** | **LLM/search/email providers, staging host, extension distribution** not chosen in PDF. | Brief technical decisions | Listed as open decisions O-02…O-06 below; architecture uses adapters so choices don't change module design. | **Yes** |
| **G-12** | **Deterministic UI labels vs DB enum values** need a canonical mapping. | Docs/API/DB consistency | Canonical table in [04 §3](04-database-design.md#3-status-and-enum-reference). Any additions must update DB + API + UI + tests. | Confirm |
| **G-13** | **"Fully funded" edge cases under A1**: what counts as "living support" (monthly stipend? only tuition waiver? health insurance/travel?). | PDF A1 | Adopt literal A1: full tuition **and** living support evidenced officially; other benefits recorded, not required. Edge cases go to admin review/Needs Verification, never guessed. Confirm whether a stipend amount threshold is needed. | Confirm (part of A1) |
| **G-14** | **Portal automation and terms**: no portal allowlist exists yet. | PDF/brief | All origins default manual (`unknown`); admin adds `allowed` only after review. | Confirm |
| **G-15** | **Data retention durations** (AI logs, commands, application logs) only partly specified. | Brief privacy + PDF 30-day backups | Proposed defaults in [07 §10.2](07-security-and-privacy.md#102-data-map-and-retention); require approval before production. | **Yes** |

### 3.3 Explicitly documented elaborations (no PDF conflict, but additions)

- Additional API endpoints beyond PDF representative list ([05](05-api-design.md)): email verification/reset, 2FA, export/delete, profile CRUD for records/languages/skills/experiences, preferred fields, documents metadata/download, matches/assessments queries, workflow list/cancel, admin portal policy and job retry/queue endpoints, notifications unread count.
- `admin_review_items` proposal; `browser_connections.token_hash` unique; minor columns noted in [04 §7](04-database-design.md#7-proposed-schema-additions-beyond-the-pdf-table-list).
- Proposed rate limits beyond PDF's five explicit limits, exact upload limits (proposed 20 MB; allow-list PDF/PNG/JPEG), session lifetimes, token TTLs, queue names, context budget numbers — all marked **Proposed**.
- Added observability/operational specifics (OpenTelemetry span propagation, alert thresholds, restore runbook) consistent with PDF.

## 4. Decisions needing approval — consolidated checklist

Status: ☐ = not yet approved. Do not start code until the required items are checked/answered.

### 4.1 Architecture baseline & assumptions

- [ ] **D-01** Approve the 12-document architecture baseline as a whole (or list required changes).
- [ ] **D-02** Approve PDF assumption **A1** (fully funded = official full tuition + living support evidence; other benefits recorded not required). Confirm any "living support" minimum definition if needed.
- [ ] **D-03** Approve **A2** (v1 one real user, multi-user-ready scoped schema/RLS).
- [ ] **D-04** Approve **A3** (English only, adults).
- [ ] **D-05** Approve **A4** (one LLM provider via adapter; owner supplies LLM + search API keys). Confirm who owns/pays keys at launch.
- [ ] **D-06** Approve **A5** (student signs into portals; platform never stores portal passwords).

### 4.2 Structural / schema decisions

- [ ] **D-07** Approve **11-module mapping** of the brief's 17 capabilities (C-01).
- [ ] **D-08** Approve **two-axis document requirement model** (Need × State) instead of flat statuses (C-02).
- [ ] **D-09** Approve **12-phase plan** and PDF-to-12 mapping; Phase 1 split into 1A (docs, done) and 1B (foundation after approval) (C-03/C-04).
- [ ] **D-10** Approve proposed **`one_time_tokens`** + email verification/password reset endpoints (G-01).
- [ ] **D-11** Approve proposed **`portal_policies`** table with default `unknown` → manual mode (G-02/G-09/G-14).
- [ ] **D-12** Approve **`student_profiles.research_interests`** (G-03) and its format (free text vs structured list).
- [ ] **D-13** Approve **account export/deletion** behavior and retention (G-04/G-15).
- [ ] **D-14** Approve **`admin_review_items`** approach (or alternative) before Phase 5 (G-05).
- [ ] **D-15** Confirm **referee-request tracking** approach and scope (G-06).
- [ ] **D-16** Confirm **primary results filtering rule** for Needs Verification items (G-07).
- [ ] **D-17** Approve structured **`destination`** on application versions and inclusion in hash (G-08).
- [ ] **D-18** Approve **admin account bootstrap** approach (G-10).
- [ ] **D-19** Approve proposed **AI/security/upload/rate-limit defaults** (limits, token TTLs, logs retention) or request changes (G-15, [07](07-security-and-privacy.md), [05 §5](05-api-design.md#5-rate-limits)).

### 4.3 Products/vendors/environments (see §5)

- [ ] **D-20** Choose **LLM provider/model** (O-02).
- [ ] **D-21** Choose **web search API** (O-03).
- [ ] **D-22** Choose **transactional email provider + sending domain** (O-04).
- [ ] **D-23** Choose **staging/production hosting** and managed PostgreSQL/Redis/object storage (O-05).
- [ ] **D-24** Choose **extension distribution** approach (unpacked/internal vs Chrome Web Store) (O-06).
- [ ] **D-25** Confirm **domain names/URLs** and privacy/legal contacts (O-13).

## 5. Open questions

Priority: **P0** blocks Phase 1B/foundation or early phases; **P1** needed before the owning phase; **P2** can be decided later.

| ID | Question | Options / recommendation | Needed by | Priority |
|---|---|---|---|---|
| **O-01** | Does the user approve the architecture baseline and assumptions A1–A5? | Approve / approve with edits / reject. Recommended: approve with any edits listed. | Before Phase 1B | **P0** |
| **O-02** | Which **LLM provider and default model** for the single adapter? (Structured outputs + budget accounting required.) | Provider/model choice; recommendation: one provider with strong structured-output/JSON-schema support, low-cost mid-tier model for extraction/drafting; keep adapter swappable. | Phase 3 (minimal adapter) / Phase 7 (full) | P1 |
| **O-03** | Which **web search API** (owner-supplied key per A4)? | Search API with programmatic results + usage limits; recommendation: one API with clear ToS/attribution and cost cap. | Phase 4 | P1 |
| **O-04** | Which **transactional email provider** and **from-domain** for verification/password reset (and optional future notifications)? | Managed email API with SPF/DKIM/DMARC support. | Phase 2 | P1 |
| **O-05** | Which **staging and production hosting platform**? | Single host (simpler/cheap) vs managed container platform; managed PostgreSQL/Redis/S3-compatible storage. Recommendation: managed container platform or single hardened host with managed Postgres/storage, chosen at Phase 1B/11. | Phase 1B (dev) / Phase 11 (prod) | P1 |
| **O-06** | **Extension distribution**: unpacked/developer mode (owner only) vs Chrome Web Store (or managed enterprise policy)? | A2 single-user v1 → unpacked/MV3 loaded locally is lowest friction; Chrome Web Store adds review latency and public privacy policy requirements. Recommendation: unpacked for v1, revisit for multi-user launch. | Phase 9 | P1 |
| **O-07** | Exact **portal policy** review process and which portals (if any) get `allowed`? | Default all manual; allowlist only after explicit review of terms/robustness. Recommendation: start all manual, evaluate one friendly portal on fake portal parity. | Phase 9/11 | P1 |
| **O-08** | **Fresh sign-in window** for approvals/deletion/export: 15 minutes proposed? | 5/15/30 min; recommendation 15 min; approval itself expires 24 h. | Phase 10 (reauth endpoint Phase 2) | P1 |
| **O-09** | **Extension token lifetime**: PDF requires revocable token without expiry; propose short-lived access token + re-pair/refresh vs long-lived revocable token. | Short-lived (≤1 h) + refresh via stored pairing, or revocable long-lived. Recommendation: revocable token with 30-day expiry and sliding renewal by `last_seen`/re-pair, exact value to approve. | Phase 9 | P1 |
| **O-10** | **Review-queue storage** approach: dedicated `admin_review_items` table vs workflow/claims state flags. | Dedicated table simpler queries/audit; or extend `agent_tasks`/`scholarship_claims` with review fields. Recommendation: dedicated table introduced in Phase 5. | Phase 5 | P1 |
| **O-11** | **Research interests** format: single free-text field vs multi-entry list? | Single text area (simplest) vs `text[]`/JSON list. Recommendation: optional `text` (≤ 1000 chars) with UI chips optional later. | Phase 2/3 | P1 |
| **O-12** | **Referee request tracking** UX: checklist item per referee (name/email requested-on/reminder) vs simple reminder note? | PDF: "track the request, not the letter." Recommendation: lightweight application checklist rows with request date/reminder, no letter storage/extraction required (or optional upload of student-owned copy only). | Phase 10 | P2 |
| **O-13** | **Legal/privacy documents and contact** (privacy notice, terms, security contact, data protection contact, jurisdiction). | Needed before public/multi-user launch. Recommendation: prepare before Phase 12 launch gate. | Phase 12 | P1 (launch) |
| **O-14** | **A1 "living support" threshold**: must a stipend meet a minimum amount/duration, or is any official living-cost support enough? | Literal A1 (any official living support) vs threshold policy. Recommendation: literal official evidence; edge cases admin review/Needs Verification. | Phase 5 | P1 |
| **O-15** | **Source re-verification cadence** and staleness rules for active cycles (e.g., re-verify every 7/14 days or when page hash changes). | Proposed: daily re-check of deadline/active cycles? Cost/time tradeoff; recommendation: weekly scheduled refresh + on-demand admin verify + manual re-verify before application approval if `verified_at` older than 14 days. | Phase 5 | P1 |
| **O-16** | **Optional TOTP**: off by default/student-optional (PDF) — keep available only or require for approvals? | Recommendation: optional enrollment; never force in v1. | Phase 2/10 | P2 |
| **O-17** | **Notifications by email** beyond verification/reset? | PDF dashboard primary; email only for account flows unless approved. Recommendation: dashboard only in v1. | Phase 8 | P2 |
| **O-18** | **LLM document processing consent** storage shape (column/consent table, per-purpose, timestamp, withdrawal). | Add `student_consents` table or JSON column on profile; recommendation: explicit `student_consents` rows (purpose, granted_at, revoked_at) for auditability — additional schema approval. | Phase 3 | P1 |
| **O-19** | **Rate limit defaults beyond PDF's five limits** (register/reset/discovery/polling). | Proposed values in [05 §5](05-api-design.md#5-rate-limits); confirm or adjust. | Phase 2+ | P2 |
| **O-20** | **Accessibility conformance target**: PDF baseline (contrast, focus, 44px) — aim for WCAG 2.2 AA? | Recommendation: WCAG 2.2 AA as target; confirm. | Phase 8/12 | P2 |
| **O-21** | **API docs/OpenAPI exposure**: public or authenticated only? | Recommendation: `/api/docs` disabled or admin-only in production; spec committed in repo. | Phase 1B | P2 |
| **O-22** | **Playwright scope for fetching**: enable public-JS-only worker fallback from Phase 4 or defer until a real JS-only official page is encountered? | Recommendation: implement adapter interface Phase 4; enable Playwright worker feature flag only when needed; worker image includes browsers when enabled. | Phase 4/8 | P2 |
| **O-23** | **Data retention numbers** (AI logs, browser commands, operational logs) and analytics (none vs product events). | Proposed defaults in [07 §10.2](07-security-and-privacy.md#102-data-map-and-retention); recommendation: no third-party analytics in v1. | Phase 12 | P2 |
| **O-24** | **Chrome Web Store privacy practices / policy** if distributed publicly; data-use disclosures for LLM consent. | Decision follows O-06. | Phase 9/12 | P2 |

> **O-18 note:** the consent requirement is PDF baseline; only its storage shape is proposed. If approved as a new table, add it to the schema additions in [04 §7](04-database-design.md#7-proposed-schema-additions-beyond-the-pdf-table-list) and [11 ADR-020](11-architecture-decisions.md#adr-020--proposed-schema-additions-approval-required).

## 6. Risk register

Scores: Likelihood (L) and Impact (I) are High/Medium/Low at v1 scale; priority = combination. Owners are role-level until implementation staffing is set (likely owner/agent developer).

| ID | Risk | L | I | Mitigation (in baseline) | Early warning / trigger | Owner |
|---|---|---|---|---|---|---|
| **R-01** | **AI fabricates scholarship facts** or marks something verified without evidence | M | High | Official-domain allowlist, quote-on-page validation, stored snapshots/claims, A1 funding rule, admin conflict review, unknown stays unknown; tests for quote rejection/A1. | Quote rejection rate, claims without evidence blocked, review-queue conflicts | Backend/AI |
| **R-02** | **Prompt injection** via malicious pages or uploaded documents causes data leak/unauthorized actions | M | High | Untrusted-content delimiting, reading steps without side-effect tools, schema validation, code-enforced permissions, no agent approve/submit; injection test corpus. | Suspicious instruction logs, output validation failures | AI/Security |
| **R-03** | **Unauthorized or duplicate submission** (approval replay, changed form, stale approval, auto-retry) | L | High | Immutable hash-bound single-use approval, fresh sign-in, 24h expiry, partial unique index, readback compare, void on material change, one-click submit, no auto-retry, `Submission Unconfirmed` on unclear result; state/hash/e2e tests. | Readback mismatch/void events, grant denials, unconfirmed submissions | Applications/Extension |
| **R-04** | **Cross-user data leak** (repo scoping bug, ID enumeration, cache key collision, admin browsing documents) | L | High | RLS + composite ownership keys + scoped repos + `404` cross-user + per-user cache keys + two-user tests every phase + admin cannot open docs by default. | Authorization failure/RLS alerts, test regression | Backend |
| **R-05** | **Portal automation breaks** (changed layout, CAPTCHA, portal blocks automation, ToS restrictions) | H | M | Typed commands, low-confidence stop, origin binding, policy default manual, manual fallback, fake portal coverage for changed layout/CAPTCHA. | Browser command failures / low-confidence stops / admin policy flags | Extension |
| **R-06** | **Stolen extension token** or malicious site tricks extension | L | High | Scoped browser-only token, hashed at rest, revocable, expiry/renewal (O-09), origin guard, minimal permissions, no cookies/history/debugger, CSP/no remote code, pairing code 5-min single use. | Revoked-token reuse attempts, origin violation alerts | Security/Extension |
| **R-07** | **Malicious upload** / parser exploit / malware hosting | M | High | Allow-list + magic bytes + size limit + malware scan + isolated parsing + private storage + signed short-lived URLs + no inline serving; upload test corpus. | Scan failures/infected count, parser resource errors | Backend/Security |
| **R-08** | **SSRF** via fetched URLs/redirects/DNS rebinding | M | High | Safe-fetch with private IP blocks, re-resolve/check each redirect, size/time caps, HTTPS only, egress allowlist; SSRF tests. | Blocked fetch targets, redirect anomalies | Backend/Security |
| **R-09** | **Secret/PII leak via logs or errors** | M | High | Structured redacted logs, Sentry scrubbing, never log prompts/doc text/tokens, secret manager, dependency/secret scan CI; log tests/manual review. | Secret scanner hits, Sentry PII filter reports | Security/Ops |
| **R-10** | **LLM cost runaway / provider outage** | M | M | Per-user/day budgets, pre-call checks, caching/hashing, timeouts/backoff, budget alerts, degradation to non-LLM paths (profile/docs usable, deterministic extraction). | Budget utilization ≥80%, provider errors/latency | AI/Ops |
| **R-11** | **Worker/job failure loses work or duplicates side effects** | M | M | Outbox in same transaction, idempotency keys/unique constraints, leases + sweeper, bounded retries, failed-job list; killed-job resume tests. | Queue age/backlog alerts, stale leases, duplicate constraint hits | Backend/Ops |
| **R-12** | **Missed deadline / timezone error** | M | High | Store source `timezone`, missing tz warning + early UTC+14 end, 30/14/7/3/1-day rechecks/notifications, calendar tests, deadline shown in source tz. | Deadline reminder anomalies, tests for timezone edge cases | Backend/UI |
| **R-13** | **Data loss / unrecoverable failure** | L | High | Encrypted PITR + versioned object storage, RPO ≤15 min/RTO ≤4 h (PDF), restore drills, deletion replay within 30-day backup window, runbooks. | Backup failure alert, missed drill, restore test failure | Ops |
| **R-14** | **Privacy/consent violation** (docs sent to LLM without consent, retention overrun, export/delete incomplete) | L | High | Explicit consent gate + recorded/withdrawable consent (O-18), data map/retention, export/delete flows, admin cannot open documents, DPIA/legal before launch. | Consent gate test failure, audit/retention job errors | Privacy/Backend |
| **R-15** | **Scope creep / Phase creep**: trying to build all 12 phases or microservices at once | M | M | Phase gates with demo + explicit go-ahead; phase-by-phase roadmap; no RAG/vector DB/microservices; foundation first; docs approved before code. | Phase gate skipped; unplanned features | Owner/PM |
| **R-16** | **Schema/migration mistakes** (RLS/composite FKs missing, destructive migration, previous-release incompatibility) | M | High | Alembic reviewed migrations, expand→contract, tested empty + previous release, RLS in same migration, separate migration role, backups before migrate. | Migration check failure, restore needed | Backend/Ops |
| **R-17** | **Accessibility / UX gaps** (status by colour, keyboard traps, small targets, mobile breakage) | M | M | PDF baseline CSS/accessibility tokens, text labels, focus states, 44px targets, contrast 4.5:1, e2e phone/desktop + axe, WCAG 2.2 AA target (O-20). | Accessibility audit failures | Frontend |
| **R-18** | **Admin overreach/privacy** (admin opens documents, overbroad ops access) | L | High | Admin uses public interfaces only, no document content by default; review queue exposes metadata/claims; audit admin actions; no break-glass in v1. | Audit anomalies, feature request for doc access | Admin/Security |
| **R-19** | **Key management failure** (owner-supplied LLM/search keys lost/leaked, no rotation) | M | M | Secret manager, encrypted secret store, never return keys in APIs/logs, rotation runbook, startup validation; key access least privilege. | Key exposure alerts, provider 401/429 spikes | Security/Ops |
| **R-20** | **Vendor / email / hosting lock-in or outage** | M | L/M | Adapters for LLM/search/email/storage; queue recovers; Redis not source of truth; staging/prod choices documented; no multi-provider v1 accepted (A4). | Provider outage, migration pain | Ops |
| **R-21** | **Chrome MV3/Extension distribution** (suspension, store review rejection/delay, permission warnings) | M | M | Server-held command state + alarms, minimal permissions, unpacked v1 option (O-06), privacy disclosures if store; fake-portal e2e. | MV3 failures, store feedback | Extension |
| **R-22** | **Abuse/rate-limit gaps** on public auth/pairing/upload endpoints | M | M | Redis rate limits per IP/user/connection, generic errors, optional CAPTCHA not used? (no — auth limits/lockouts), alerting; test coverage. | 429 spikes, failed-login spikes | Backend/Security |
| **R-23** | **LLM/search contract drift** (provider schema changes break agents) | M | M | Adapter isolation, schema_version pinning, recorded-output fixtures, paid live smoke suite, startup/config validation, retries + review routing. | Live smoke failures, validation error spikes | AI |
| **R-24** | **Review queue flooding / manual workload** (too many low-confidence items) | M | L | Confidence thresholds, retries only 2, dedupe conflicts, only material conflicts routed; admin filters/priorities; later tune prompts. | Queue depth/age | Admin/AI |
| **R-25** | **LLM response non-determinism in tests** causing flaky CI | M | M | Fixed recorded replies for CI; live tests opt-in; schema-based assertions; no live provider in required CI. | Flaky AI tests | AI/QA |

## 7. Dependencies on external decisions

| Dependency | Blocks | Decision |
|---|---|---|
| LLM provider/model + API key | Phases 3, 5, 7 (LLM steps), 10 | O-02, A4 |
| Web search API + key | Phase 4 | O-03, A4 |
| Email provider/domain | Phase 2 verification/reset end-to-end | O-04 |
| Hosting/managed services | Phase 1B/11/12 deployment | O-05 |
| Extension distribution & privacy policy | Phase 9/12 release | O-06, O-13, O-24 |
| Portal policy decisions | Real portal automation (none assumed) | O-07 |
| Legal/privacy docs & jurisdiction | Public/multi-user launch | O-13 |
| Research interests format | Phase 2 profile schema/UI | O-11 |
| Consent storage shape | Phase 3 schema/consent UI | O-18 |
| Review-queue storage | Phase 5 | O-10 |
| Staleness/verification cadence | Phase 5 scheduling/cost | O-15 |

## 8. Phase 1 approval and handoff

**What is ready now**

- 12 architecture documents + [README index](README.md) committed to `ScholarAI` under `docs/architecture/`, root README updated with overview/status, reference PDF under `docs/reference/`.
- Mermaid diagrams validated (see docs/architecture/README for validation note).
- No code/config/dependencies/migrations were created; existing repository README content preserved and extended.

**What is explicitly NOT done (waiting for approval)**

- Phase 1B foundation bootstrap (repo scaffolding, Docker Compose, CI, module skeletons, import-linter config, fake-portal prototype).
- Any auth/profile/upload/research/verification/AI/UI/extension/application code, migrations, package installation, or external portal access.
- Provider/vendor selection (LLM/search/email/hosting), domain setup, legal documents.

**Required from user to proceed**

1. Answer/approve **D-01…D-19** (or at least D-01 through D-10) and mark any edits.
2. Answer **O-01** (approval) and, before the relevant phase, **O-02…O-07, O-10, O-11, O-14, O-18** as listed.
3. Confirm anything in §3 you want changed before the baseline becomes the implementation contract.

**Next phase on approval:** **Phase 1B — Foundation bootstrap** (monorepo skeleton + Docker Compose + CI + module boundary enforcement + fake-portal prototype), demo it, and wait for go-ahead before **Phase 2 — Auth & profiles**.

> If any answer changes C-01/C-02/C-03, the corresponding documents ([02](02-system-architecture.md), [04](04-database-design.md), [05](05-api-design.md), [09](09-project-structure.md), [10](10-development-roadmap.md), [11](11-architecture-decisions.md)) must be updated and re-approved first.
