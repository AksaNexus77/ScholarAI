# ScholarAI — Architecture Baseline (Phase 1)

> **Status:** 📝 **Draft for approval** — Phase 1A (architecture & planning) complete; **no implementation has started**.
> **Date:** 25 December 2026
> **Primary reference:** [*Scholarship Platform Architecture and Technical Design.pdf*](../reference/Scholarship%20Platform%20Architecture%20and%20Technical%20Design.pdf) (20 pages, draft for approval, 7 Mermaid diagrams)
> **Repository:** [AksaNexus77/ScholarAI](https://github.com/AksaNexus77/ScholarAI)

This folder contains the Phase 1 architecture and technical design baseline for **ScholarAI**, an AI-powered platform that discovers, verifies, matches, and assists students with **fully funded Master's scholarship applications worldwide**. It restates and elaborates the reference PDF, covers every section required by the project brief, and records every deviation, proposed addition, risk, and open decision.

> **Read this first:** approve the baseline and the open decisions in [12 — Risks and open questions](12-risks-and-open-questions.md) before any code is written. Silence is not approval.

## 1. Document index

| # | Document | What it covers | PDF source |
|---|---|---|---|
| 01 | [Project overview](01-project-overview.md) | Vision, scope included/excluded, users/roles, functional requirements (`FR-*`), business rules, non-functional requirements, assumptions A1–A5 | §1, §5, §6, §12 |
| 02 | [System architecture](02-system-architecture.md) | Modular monolith + workers + scheduler + independent extension, 11 modules and dependency rules, outbox, technology stack, Celery/Redis justification, queue design, AI summary, key flows | §2–§4, §10–§11 |
| 03 | [System diagrams](03-system-diagrams.md) | 10 validated Mermaid diagrams: high-level architecture, module dependencies, module layering, AI orchestration, end-to-end workflow, 21-step sequence, application state machine, extension architecture/sequence, deployment | Diagrams 1–7 + §5, §7 |
| 04 | [Database design](04-database-design.md) | Conventions, ownership classes/RLS, all tables + constraints/indexes, statuses/enums, immutability/version/approval/audit history, ER diagrams, proposed additions, migrations, data lifecycle | §6, Diagram 5 |
| 05 | [API design](05-api-design.md) | Conventions (cookies/CSRF, extension bearer, errors, pagination, rate limits), endpoint catalogue for 12 areas, representative endpoint specs, error codes, contract governance | §9, §5 |
| 06 | [AI agent architecture](06-ai-agent-architecture.md) | Principles, shared agent contract, validation/retries/review routing, all 10 agents with responsibilities/tools/dependencies/failure/human gates, orchestration, tool permissions, budgets, provider adapter, approval boundaries, testing | §4, §5, §10, §13 |
| 07 | [Security and privacy](07-security-and-privacy.md) | Threat model + required mitigations, auth/session security, authorization/RLS, extension security, LLM/prompt security, upload/SSRF controls, secrets, privacy/data lifecycle, logging/alerts/incident response, secure development | §6–§7, §9–§10, §12 |
| 08 | [Deployment architecture](08-deployment-architecture.md) | Environments, topology, Docker Compose local stack, containers, CI/CD release pipeline, scaling, backups/DR (RPO/RTO), observability, runbooks, release checklist, cost/capacity | §2, §10–§13 |
| 09 | [Project structure](09-project-structure.md) | Planned monorepo tree, 11 module layouts/ownership, boundary enforcement, contracts, web/extension/workers/tests/docs layout, conventions, current Phase 1 status | §3–§4, §7, §13 |
| 10 | [Development roadmap](10-development-roadmap.md) | 12 phases mapped to PDF's 10 phases, dependencies, features/tests/done-when/demo per phase, testing strategy (6 levels), CI gates, phase sign-off | §12–§13 |
| 11 | [Architecture decisions](11-architecture-decisions.md) | 20 ADRs with decision, alternatives, reason, consequences, status and revisit triggers (8 from PDF + proposed stack/security decisions) | §11 + proposed |
| 12 | [Risks and open questions](12-risks-and-open-questions.md) | Baseline provenance/repo findings, assumptions, conflicts/gaps with dispositions, consolidated approval checklist (D-01…D-25), open questions (O-01…O-24), 25-item risk register, next steps | Whole document |

**Supporting files**

- Root [README.md](../../README.md) — project brief preserved and updated with architecture links/status.
- [Reference PDF](../reference/Scholarship%20Platform%20Architecture%20and%20Technical%20Design.pdf) — immutable primary reference baseline.
- This document — index, quick orientation, approval checklist.

## 2. Architecture at a glance

```text
Student ──► Next.js web dashboard ──┐
   │                                 ├──► TLS proxy ──► FastAPI API (monolith)
   └──► Chrome extension (MV3) ──────┘                    │
        (types commands only on bound HTTPS portal)        ├──► PostgreSQL (source of truth, RLS)
                                                           ├──► Redis (Celery broker, rate limits)
                                                           ├──► Object storage (private files)
                                                           │
                         Celery workers ◄── outbox/Celery ─┤
                         Celery Beat (exactly 1) ──────────┘
                                 │
                                 └──► official sites, search API, LLM provider, email
```

- **Mandatory architecture:** **modular monolith** (one codebase/image; 11 modules with `api/application/domain/infrastructure` layers; cross-module imports only via `public.py` or events; `import-linter` in CI) + **separate background worker processes** (Celery + Redis + Celery Beat; same monolith code/image, three roles: API, worker, scheduler) + **independent Chrome Extension (Manifest V3)**.
- **No microservices, no RAG/vector database in v1.**
- **Stack:** Next.js / React / TypeScript / Tailwind / accessible components; Python / FastAPI / Pydantic / SQLAlchemy / Alembic; PostgreSQL with full-text search; Celery + Redis; TypeScript MV3 extension; Docker Compose; GitHub Actions; JSON logs, OpenTelemetry, Sentry.
- **AI layer:** 10 scoped agents inside the AI orchestration layer; persisted state-machine orchestrator (not a free-running agent); long-running work in workers; shared Pydantic contract; every call logs tokens/cost; **no agent can approve or submit**.
- **Scope:** Master's-only, fully funded-only worldwide in primary results; uncertain funding = **Funding Needs Verification** (never counted as verified); Bachelor's/PhD/diploma/partially funded excluded from primary results.
- **Documents optional always**; requirement status is two-axis (**Need** × **State**); no AI silent preference changes; no fabricated facts, grades, scores, documents, signatures, or declarations.
- **Approval:** immutable application version SHA-256 hash bound to **Approve & Apply**; fresh sign-in; single-use; 24-hour expiry; any material change or readback mismatch voids approval; submit never auto-retried; unclear result = **Submission Unconfirmed**.
- **Extension:** never calls an LLM; minimal permissions (`storage`, `alarms`, `scripting`); host access per portal; no `history`/`cookies`/`debugger`; typed commands `inspect, fill, select, attach, next, readback, submit`; actions only on the bound HTTPS origin; pauses for CAPTCHA/OTP/declarations/login; low confidence stops (never guesses); per-portal policy defaults to manual.

## 3. Module map (brief → 11-module monolith)

| Brief capability | Module in baseline | Owns |
|---|---|---|
| Authentication, User Management | `identity` | accounts, roles, sessions, tokens |
| Student Profiles, Academic Records, Preferred Academic Fields | `profiles` | profile, academic records, languages, skills, experiences, field taxonomy, preferred fields |
| Documents | `documents` | files, versions, extraction, expiry, scan state |
| Scholarship Discovery, Scholarship Verification | `scholarships` | programmes, cycles, sources, claims/evidence, requirements, funding, policies |
| Eligibility Assessment, Scholarship Matching | `assessment` | assessments, criteria/gaps, matches |
| Application Management, Application Approval | `applications` | applications, immutable versions, approvals, submissions |
| Browser Connections | `browser` | pairings, connections, commands/results |
| Notifications | `notifications` | dashboard notifications |
| AI Orchestration | `ai` | workflows, tasks, logs, budgets, LLM adapter, agent step registry |
| Audit Logs | `audit` | append-only audit log |
| Administration | `admin` | review queue, jobs, portal policy operations (public interfaces only) |

Dependency directions (PDF Diagram 2): `admin → scholarships/ai`; `browser → applications`; `applications → assessment/documents/profiles/ai`; `assessment → profiles/documents/scholarships`; `scholarships → ai`; `documents → ai/identity`; `profiles → identity`; `identity → audit`; events → `notifications` and `audit`. `ai` depends on no business module.

## 4. Key decisions at a glance

| Decision | Chosen | Rejected/deferred | See |
|---|---|---|---|
| System shape | Modular monolith + worker/scheduler processes + independent MV3 extension | Microservices | ADR-001, 012 |
| Background jobs | Celery + Redis + single Celery Beat | Dramatiq, RQ, cloud queue | ADR-002 |
| Web auth | Server-side rotating sessions, HttpOnly cookie + CSRF | JWT in browser | ADR-003 |
| Extension transport | Poll commands on `chrome.alarms` + server-held state | WebSocket | ADR-004 |
| Eligibility | Deterministic rules in code (`pass/fail/unknown`; unknown ≠ pass) | LLM decides | ADR-005 |
| Catalogue search | PostgreSQL full-text search | Vector DB / RAG | ADR-006 |
| Catalogue/data ownership | Shared scholarship catalogue; private user-owned applications | Copy per user | ADR-007 |
| AI orchestration | Persisted state machine + schema-validated agent steps | Autonomous agent framework | ADR-008 |
| Approval | Immutable version + SHA-256 hash + single-use 24 h approval + readback + void on change | Editable/reusable approval | ADR-013 |
| Per-portal automation | Default `unknown` → manual; allowlist only after review | Automate everywhere | ADR-018 |
| Data isolation | `user_id NOT NULL` + PostgreSQL RLS + composite ownership keys + `404` cross-user | App filtering only | ADR-010, 07 |

Full reasoning, consequences, and revisit triggers: [11 — Architecture decisions](11-architecture-decisions.md).

## 5. What is new/proposed vs the PDF (needs approval)

Everything below is marked **Proposed** in the documents and requires approval; the PDF baseline is otherwise preserved.

1. **`one_time_tokens`** table + email verification/password reset endpoints/flows (brief requires them; PDF schema doesn't model them).
2. **`portal_policies`** table (`origin UNIQUE`, `policy ∈ allowed/manual_only/unknown`, `notes`, `reviewed_at`; default `unknown` → manual mode) — PDF risk response calls for a per-portal policy flag but has no table.
3. **`student_profiles.research_interests`** — profile brief lists it; PDF columns omit it.
4. **`admin_review_items`** (or equivalent explicit review-queue storage) — PDF API mentions review queue but schema has no dedicated table.
5. **Structured `application_versions.destination`** (`origin`, `apply_url`, `portal_name`, `policy`) included in version hash — extension origin binding.
6. **Student consent storage** (`student_consents` proposed, O-18) for LLM document processing.
7. **Minor columns** (`email_verified_at`, `is_current`, `file_name`, `void_reason`, agent attempts/error, unique connection token hash).
8. **Elaborated API endpoints** (beyond PDF representative list), proposed rate-limit/upload/retention defaults, 10-agent determinism split, 12-phase split (PDF 4 → 4+5, PDF 10 → 11+12), and Phase 1 split (1A docs this pass; 1B foundation after approval).

Exact dispositions, rationale, and conflicts (17 vs 11 modules, flat vs two-axis doc statuses, 12 vs 10 phases): [12 — Risks and open questions §3](12-risks-and-open-questions.md#3-conflicts-and-gaps-found-with-disposition).

## 6. Approval checklist (summary — full list in 12 §4)

- [ ] **D-01** Approve the 12-document architecture baseline (or list changes).
- [ ] **D-02…D-06** Approve assumptions **A1–A5** (A1 fully funded definition; A2 single real user/multi-user-ready schema; A3 English/adults; A4 single LLM provider + owner-supplied LLM/search keys; A5 student signs into portals, no stored portal passwords).
- [ ] **D-07…D-09** Approve 11-module mapping, two-axis document requirement model, and 12-phase plan/Phase 1A→1B split.
- [ ] **D-10…D-18** Approve schema/behavior proposals: `one_time_tokens`, `portal_policies` (default manual/unknown), `research_interests`, export/deletion, `admin_review_items`, referee tracking scope, primary-results filtering rule (Needs Verification labelled, never verified), structured `destination`, admin bootstrap.
- [ ] **D-19** Approve proposed security/upload/rate-limit/retention defaults (or request changes).
- [ ] **D-20…D-25 / O-02…O-06** Decide LLM provider/model, web search API, email provider/domain, staging/prod hosting, extension distribution (unpacked vs Chrome Web Store), domains/legal contacts.
- [ ] **O-01** Explicit approval to proceed to Phase 1B foundation.

Full open questions with recommendations and phase deadlines: [12 §5](12-risks-and-open-questions.md#5-open-questions).

## 7. Reading order

- **Decision maker / reviewer:** this page → [12 Risks and open questions](12-risks-and-open-questions.md) → [01 Project overview](01-project-overview.md) → [02 System architecture](02-system-architecture.md) → [11 Architecture decisions](11-architecture-decisions.md) → skim 03–10.
- **Implementer:** 01 → 02 → 03 → 04 → 05 → 06 → 07 → 08 → 09 → 10 → 11 → 12.
- **AI/agent implementer:** 02 → 06 → 04 → 05 → 07 → 10.
- **Security reviewer:** 07 → 04 → 05 → 06 → 08 → 09.

## 8. Status, scope, and conventions

- **Phase 1 status:** Architecture & planning complete pending approval; **no application code, frontend/backend logic, migrations, packages, framework scaffolding, API implementations, scraping, or extension code were created**, per brief. Existing repo README content preserved and extended.
- **Evidence rule:** facts in these docs cite the PDF ("PDF"), the project brief ("brief"), or are marked **Proposed**. Where brief and PDF conflict, the disposition is documented in [12 §3](12-risks-and-open-questions.md#3-conflicts-and-gaps-found-with-disposition).
- **Diagram rule:** Mermaid blocks in these docs are syntax-validated; diagrams are updated with the code/design change that affects them (03 §10). State counts at baseline: 11 modules, 10 agents, 12 application statuses, 5 funding statuses, 2 Need values × 5 State values, 7 browser commands.
- **Status naming:** canonical API/DB values and display labels are in [04 §3](04-database-design.md#3-status-and-enum-reference); UIs always show a text label (never colour alone).
- **Definition of done for any phase:** phase-specific checks **and all earlier tests pass**, demo shown, **explicit go-ahead received** (see [10 §1](10-development-roadmap.md#1-phase-governance-rules)).
- **Next step after approval:** Phase 1B — Foundation bootstrap (repo skeleton, Docker Compose, CI, module boundary enforcement, typed contract generation, fake-portal prototype). Then demo and wait for go-ahead before Phase 2 — Auth & profiles.

## 9. Maintenance

- Update the affected document(s) and ADR in the same change as any code/design change to boundaries, schema, statuses, agents, endpoints, security controls, or deployment.
- Never delete PDF-mandated decisions without a superseding ADR accepted by the user.
- Keep this index and the root README links in sync; validate Mermaid blocks in PRs.
- Document version: **Phase 1A baseline v1.0 (25 Dec 2026)** — draft for approval.
