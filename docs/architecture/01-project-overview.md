# 01 — Project Overview

> **Status:** Phase 1 architecture baseline — draft for approval.
> **Primary reference:** [`Scholarship Platform Architecture and Technical Design.pdf`](../reference/Scholarship%20Platform%20Architecture%20and%20Technical%20Design.pdf) (20 pages, dated 25 December 2026, status "Draft for approval").
> This document restates and organizes the PDF's product scope and adds requirement traceability. Where it adds detail that is not in the PDF, the addition is marked **Proposed**.

## 1. Product vision

**ScholarAI** is an AI-powered autonomous scholarship application platform. It helps students **discover, verify, evaluate, prepare, and apply** for **fully funded Master's degree scholarships worldwide**.

The platform is not a generic scholarship search engine and not an autonomous "bot" that applies behind the student's back. Its value comes from four properties:

1. **Verified facts** — every important scholarship fact is backed by a quote from an official source and a verification date; uncertain facts stay uncertain.
2. **Personal fit** — eligibility and matching use the student's own verified profile, optional documents, and explicitly selected academic fields.
3. **Assisted preparation** — AI drafts answers and plans browser actions, but never invents qualifications and never submits without the student's version-specific approval.
4. **Student-controlled execution** — the independent Chrome extension acts only in the student's own browser, on the bound portal origin, with typed commands and a readback before submission.

The internal dashboard is the primary notification, review, and approval centre.

## 2. Scope

### 2.1 In scope

- Student accounts, secure sessions, email verification, password reset, account deletion, and role-based access (single real user in v1, multi-user-ready from day one).
- Rich student profiles: personal, academic, professional, language qualifications, and multi-select preferred academic fields in a searchable hierarchy.
- Optional document management with multiple uploads, categories, versions, expiry tracking, extraction, statuses, and user-scoped access.
- Discovery and official-source verification of **Master's, fully funded, worldwide** scholarships.
- Deterministic eligibility assessment, explainable matching, and missing-information / missing-document detection.
- Application preparation, immutable versioning, hash-bound single-use approval, browser-assisted filling, submission verification, and status tracking.
- Dashboard with ten sections: Overview, Scholarship Discovery, Application Management, Notifications, My Profile, My Documents, Preferred Academic Fields, Browser Connection, AI Agent Activity, Settings and Security.
- AI orchestration layer with ten scoped agents inside the backend, executed by background workers.
- Independent Chrome extension (Manifest V3) connected through an authorized, revocable pairing.
- Audit logging, notifications, administration/review queue, and operational tooling.

### 2.2 Out of scope (explicit exclusions)

| Exclusion | Source |
|---|---|
| Bachelor's, PhD, diploma, and other non-Master's opportunities in primary results | Requirements |
| Partially funded opportunities in primary results; "fully funded" is never assumed without evidence | Requirements + PDF A1 |
| Storing portal passwords or creating portal accounts on the student's behalf | PDF A5 |
| Automatically paying application fees | PDF |
| Bypassing CAPTCHA, OTP, identity verification, portal security controls, or website restrictions | Requirements + PDF |
| Accessing unrelated browsing history, cookies, or debugger APIs from the extension | PDF |
| Microservices, RAG, or a vector database in v1 | PDF decisions |
| Languages other than English in v1; minors as users | PDF A3 |
| Visa processing, admission applications separate from scholarship applications, financial advice | Out of product vision (no PDF conflict) |

### 2.3 Scope rules for scholarship results

- **Degree level:** every `scholarships` row has `degree_level = 'masters'`.
- **Funding:** only opportunities with official evidence of **full tuition and living support** (PDF A1) may be labelled **Verified Fully Funded**. Opportunities with insufficient funding evidence are labelled **Funding Needs Verification** — never auto-classified as fully funded.
- **Primary results:** exclude non-Master's records, `not_fully_funded`, `source_unavailable`, and `deadline_expired` records from default discovery/matching lists. `funding_needs_verification` records may appear only with an explicit "Needs Verification" label and are never counted as verified matches. *(Display rule derived from requirements + PDF funding statuses; see 12 §3.)*
- **Worldwide:** no default country restriction; country is a filter.

## 3. Users, roles, and tenancy

| Actor | Description | Access |
|---|---|---|
| **Student** | The account owner. In v1 there is one real student; every owned row is already scoped by `user_id`. | Own profile, academic records, preferred fields, documents, assessments, matches, applications, approvals, notifications, own browser connections, own workflows. |
| **Admin** | Platform operator using the review queue and operations screens. | Review queue, verification conflicts, jobs/operations. Uses module public interfaces. **Cannot open student documents by default** (PDF security). |
| **Extension device** | A paired Chrome extension instance. Not a user. | Only `/api/v1/browser/*` endpoints with a revocable, scoped bearer token. |
| **Worker / Scheduler** | Internal processes from the same monolith image. No external API access. | Internal module services; acts on behalf of a user (`user_id` in workflow context) or as system for scheduled jobs. |
| **External services** | LLM provider, web search API, official scholarship websites, email provider, object storage. | Only via adapters, least-privilege credentials, and network controls. Untrusted content is always treated as data. |

**Multi-user foundation (PDF A2):** every owned table carries `user_id NOT NULL` with PostgreSQL row-level security; child rows use composite ownership keys such as `(application_id, user_id)`. API queries are always scoped to the caller; another user's record returns **404**. Per-user cache keys and two-user isolation tests are mandatory.

## 4. Functional requirements

Requirement IDs are used for traceability in later phases and tests.

### 4.1 Accounts and authentication (`FR-AUTH`)

| ID | Requirement |
|---|---|
| FR-AUTH-1 | Register with email and password; email is unique (case-insensitive); email verification is required before account activation. |
| FR-AUTH-2 | Login, logout, and server-side session management with rotating sessions, CSRF protection for cookie-authenticated requests, throttling (login limit 5/min), and optional TOTP. |
| FR-AUTH-3 | Password reset via single-use, time-limited, hashed token delivered by email. |
| FR-AUTH-4 | Account deletion after fresh sign-in: removes files and personal rows; audit entries are kept without personal data; deleted data leaves backups after 30 days. |
| FR-AUTH-5 | Data export on request (privacy requirement). |
| FR-AUTH-6 | Role-based access control (`student`, `admin`) with least privilege; account status supports active/disabled states. |

### 4.2 Student profile and academic records (`FR-PROFILE`)

| ID | Requirement |
|---|---|
| FR-PROFILE-1 | Personal information: full name, email, nationality, country of residence, contact information, date of birth, address, and other optional information (PDF `student_profiles`). |
| FR-PROFILE-2 | Academic history: one or more records with level (current/previous), institution, department, major, grade, grade scale, and graduation year. Grades on different scales are **not converted by guesswork**; incomparable scales resolve to **Unknown** (PDF). |
| FR-PROFILE-3 | Research interests (proposed column `student_profiles.research_interests`; needed to satisfy the profile brief — see 04 and 12). |
| FR-PROFILE-4 | Skills and experiences: work, internships, projects, leadership, volunteering, publications, awards and achievements (stored as `skills` + typed `experiences`). |
| FR-PROFILE-5 | Language qualifications: IELTS, TOEFL, PTE, Duolingo English Test, and other tests, with scores, test date, expiry date, and optional certificate link. |

### 4.3 Preferred academic fields (`FR-FIELDS`)

| ID | Requirement |
|---|---|
| FR-FIELDS-1 | A searchable taxonomy with four levels: **Category → Discipline → Specialization → Sub-specialization**, stored in `academic_fields` (self-referencing `parent_id`, `level`, `name`). |
| FR-FIELDS-2 | Students can select multiple fields, add a custom text field where the taxonomy has no match (`preferred_fields.custom_text`), and add, remove, or update selections. |
| FR-FIELDS-3 | Matching considers student-selected field preferences. AI may suggest additional fields, but suggestions **never silently modify** preferences; the student must explicitly accept them. |
| FR-FIELDS-4 | Seed examples cover at least: Artificial Intelligence, Computer Science, Software Engineering, Machine Learning, Data Science, Cybersecurity, Information Technology, Computer Engineering, Cloud Computing, Robotics, Natural Language Processing, Electrical Engineering, Mechanical Engineering, Civil Engineering, Biomedical Engineering, Business Administration, Economics, Mathematics, Environmental Science, Biotechnology, Public Health, Education. |

### 4.4 Optional documents (`FR-DOC`)

| ID | Requirement |
|---|---|
| FR-DOC-1 | Document uploads are **always optional** during registration and profile completion; the platform is usable with zero documents. |
| FR-DOC-2 | Categories: academic documents, degree certificates, transcripts, enrollment certificates, language certificates, passport/identity, CV/resume, motivation letters, statements of purpose, recommendation letters, research papers, research proposals, publications, awards and honors, internship/employment certificates, other supporting documents. |
| FR-DOC-3 | Support multiple uploads, file replacement (new version), deletion, version history, upload timestamps, metadata, expiry tracking, secure storage, validation, and per-user access permissions. |
| FR-DOC-4 | Requirement evaluation separates **Need** (`required` / `optional`) from **State** (`available`, `missing`, `needs_verification`, `pending_review`, `expired`). The UI may show a single badge derived from the pair. |
| FR-DOC-5 | A new upload, replacement, or expiry change triggers re-evaluation of affected eligibility assessments, matches, and application gaps. |
| FR-DOC-6 | Missing required items are reported in the dashboard with: what is missing, why it is needed, and how to supply it later. |
| FR-DOC-7 | AI may draft motivation letters/statements of purpose only from verified student information. It never fabricates recommendation letters, signatures, grades, test scores, qualifications, achievements, or legal declarations. |

### 4.5 Scholarship discovery and verification (`FR-SCH`, `FR-VER`)

| ID | Requirement |
|---|---|
| FR-SCH-1 | Discover Master's-only, fully funded opportunities worldwide from official sources: university websites, government scholarship portals, and official scholarship program websites. Other sources may help discovery; official sources are required for verification. |
| FR-SCH-2 | Capture for every scholarship: name, university or sponsoring organization, country, eligible academic fields, funding details, nationality requirements, academic eligibility, language requirements, required documents, application deadline, official application URL, verification source, and last verification date. |
| FR-SCH-3 | Model yearly repetition as separate intake **cycles**, each with its own deadline, rules, funding, and sources. |
| FR-SCH-4 | Record prerequisites such as "university admission required first"; record referee requests (track the request, not the letter); never pay application fees automatically; provide an **Apply manually** path for email, post, or unsupported portals (PDF). |
| FR-SCH-5 | Deadlines keep their source time zone. If no time zone is given, warn and treat the deadline as ending early (**UTC+14**, PDF). Deadlines are rechecked at 30, 14, 7, 3, and 1 days before the deadline. |
| FR-SCH-6 | Funding status is one of: **Verified Fully Funded**, **Funding Needs Verification**, **Not Fully Funded**, **Source Unavailable**, **Deadline Expired**. "Verified" requires A1 evidence (full tuition + living support) from an official domain for the current cycle. |
| FR-VER-1 | Every important scholarship claim has a source, a verbatim quote, and a fetch date (`scholarship_sources`, `scholarship_claims`). A claim whose quote is not found on the fetched page is rejected. |
| FR-VER-2 | Conflicts between sources go to the admin review queue; uncertain facts remain unknown/Needs Verification. |
| FR-VER-3 | Source snapshots are stored (content hash + snapshot key) for audit and re-verification. |

### 4.6 Eligibility and matching (`FR-ELIG`, `FR-MATCH`)

| ID | Requirement |
|---|---|
| FR-ELIG-1 | Assess each student × cycle against structured requirements (eligibility, nationality, language, documents). Outcomes are **pass**, **fail**, or **unknown**; unknown is **never** treated as pass. Rules are decided by deterministic code, not by an LLM. |
| FR-ELIG-2 | Produce an explanation per criterion and an `input_hash` so stale assessments are detected when profile, documents, or scholarship rules change. |
| FR-MATCH-1 | Rank assessed scholarships for a student using eligibility, profile, and selected preferred fields; return score and human-readable reasons. |
| FR-MATCH-2 | Identify missing information and documents per scholarship and notify the student. Re-evaluate after the student supplies items. |

### 4.7 Applications, approval, and submission (`FR-APP`)

| ID | Requirement |
|---|---|
| FR-APP-1 | Application statuses: **Discovered → Verified → Matched → Preparing ⇄ Missing Information → Ready for Review → Awaiting Approval → Submitted** or **Submission Unconfirmed → Under Review → Accepted** or **Rejected**. The last three are entered by the student. |
| FR-APP-2 | Every application version is **immutable** and has a SHA-256 hash over answers, file checksums, declarations, and destination. |
| FR-APP-3 | "Approve & Apply" approves **that version hash only**; it is single-use, expires after **24 hours**, and requires a fresh sign-in. One live approval per version. |
| FR-APP-4 | Before submitting, the extension reads the form back. Any difference, or any change to the profile, file, or scholarship rules used, voids the approval; the student must review and approve the updated version. |
| FR-APP-5 | The student personally ticks legal declarations. AI drafts never include ticked declarations or signatures. |
| FR-APP-6 | Submit is never retried automatically. Success requires a recognised confirmation; unclear results become **Submission Unconfirmed**. |
| FR-APP-7 | Unsupported, email, or postal portals get the **Apply manually** path; the platform still tracks status and deadlines. |

### 4.8 Browser connection (`FR-BROWSER`)

| ID | Requirement |
|---|---|
| FR-BROWSER-1 | The student pairs their own Chrome browser via a one-time code valid for 5 minutes, exchanged for a revocable token usable only on browser endpoints. |
| FR-BROWSER-2 | The extension uses Manifest V3 with minimum permissions: `storage`, `alarms`, `scripting`; host access is requested per portal. No `history`, `cookies`, or `debugger`. |
| FR-BROWSER-3 | The extension never calls an LLM and never runs downloaded code. It executes typed commands only: `inspect`, `fill`, `select`, `attach`, `next`, `readback`, `submit`. |
| FR-BROWSER-4 | Page actions run only on the HTTPS origin bound to the application. If the browser is closed, commands wait then expire; expired portal sessions pause and ask the student to sign in; changed layout or low confidence stops and shows the field — never guesses. |
| FR-BROWSER-5 | If interrupted during submit, the result is marked **Submission Unconfirmed**. The server holds state so commands are resumable after MV3 service-worker suspension. |
| FR-BROWSER-6 | Per-portal automation policy is enforced: manual mode when automation is forbidden or unclear. Files are attached via one-time, short-lived download links; if a portal blocks automated attaching, the student attaches the file. |

### 4.9 Notifications, dashboard, AI activity, admin, and audit (`FR-NOTIF`, `FR-UI`, `FR-AI`, `FR-ADMIN`, `FR-AUDIT`)

| ID | Requirement |
|---|---|
| FR-NOTIF-1 | Notification kinds: new scholarship matches, missing documents, missing information, upcoming deadlines, application updates, ready-for-approval alerts, browser connection problems. Dashboard is primary; deduplicate per `(user_id, dedupe_key)`; support read state. |
| FR-UI-1 | Dashboard sections: Overview, Scholarship Discovery, Application Management, Notifications, My Profile, My Documents, Preferred Academic Fields, Browser Connection, AI Agent Activity, Settings and Security. |
| FR-UI-2 | Design baseline (PDF): clean minimal layout, light theme first, blue primary `#2563EB`, orange only for the main action, Plus Jakarta Sans. Statuses always include a text label (not colour alone); visible keyboard focus; touch targets ≥ 44 px; text contrast ≥ 4.5:1. |
| FR-AI-1 | Ten agents inside the AI orchestration layer: Profile, Document, Research, Verification, Eligibility, Matching, Application, Browser, Notification, Tracking. Orchestration is a persisted state machine, not a free-running agent. |
| FR-AI-2 | Shared agent contract: input `{workflow_id, task_id, user_id, input, schema_version}`; output `{status, output, evidence, errors}`. Invalid output is retried twice, then sent to human review. Network errors use backoff. Every call logs tokens and cost. **No agent can approve or submit.** |
| FR-AI-3 | Per-user and per-day LLM budgets; page hashing and caching; explicit student consent before documents are sent to an LLM provider. |
| FR-ADMIN-1 | Admin review queue for verification conflicts and invalid outputs; job/operations views; actions through module public interfaces. Admins cannot open documents by default. |
| FR-AUDIT-1 | Append-only audit log for security- and approval-relevant actions; actor, action, entity, metadata; no secrets; personal data removed on account deletion. |

## 5. Business rules (authoritative summary)

1. **No fabrication:** grades, test scores, qualifications, achievements, signatures, recommendation letters, and legal declarations are never generated. Draft text uses only confirmed facts; gaps become questions.
2. **No silent classification:** funding is `funding_needs_verification` unless official A1 evidence exists for the current cycle; unknown eligibility is `unknown`, never `pass`.
3. **Optional documents:** no workflow step may require a document for registration or basic profile use.
4. **No silent preference changes:** AI field suggestions require explicit student acceptance.
5. **Version-specific approval:** approval binds to an immutable version hash; single-use; 24-hour expiry; fresh sign-in; void on any material change or readback mismatch.
6. **Consent before LLM processing of documents:** recorded per student; uploading without consent is allowed, but LLM extraction waits for consent (deterministic metadata/scanning still works).
7. **Manual fallback:** unsupported portals, forbidden automation, CAPTCHA/OTP/identity checks, or blocked file attachment always fall back to the student.
8. **Student owns the portal session:** the platform never stores portal passwords; the student signs in inside their own browser.
9. **Deadline safety:** missing time zone → warn and treat as ending early (UTC+14). Recheck at 30/14/7/3/1 days.
10. **Delete means delete (within backup window):** account deletion removes files and personal rows; backups age out within 30 days; audit entries remain without personal data.

## 6. Non-functional requirements

| Area | Requirement | Source / target |
|---|---|---|
| Security | Defense in depth, least privilege, RLS, CSRF, Argon2id, rate limits, SSRF protection, malware scanning, signed time-limited file URLs, secret manager, redacted logs | PDF security + requirements |
| Privacy | Consent for LLM document processing; export and delete on request; admin cannot open documents by default; data minimization | PDF + requirements |
| Isolation | Two-user tests prove one user cannot read or infer another's data; cross-user access returns 404 | PDF |
| Reliability | Idempotent jobs, retry limits, failed-job list, outbox events, resumable workflows, single scheduler | PDF |
| Backups / DR | Point-in-time database recovery and versioned files; **RPO ≤ 15 minutes**, **RTO ≤ 4 hours**; encrypted backups and restore drills | PDF |
| Performance | Interactive API calls (CRUD, reads) stay responsive; long-running work (research, fetch, OCR, AI, matching) is asynchronous. Target: p95 API latency < 500 ms for non-AI CRUD at v1 scale (proposed target, to validate in Phase 1). | Proposed target |
| Scalability | One real user in v1, but user-scoped records, queue-based workers, and horizontal worker scaling by queue; modules extractable later only if justified | PDF A2 + requirements |
| Maintainability | Modular monolith with `api / application / domain / infrastructure` layers; cross-module imports only via `public.py` or events; `import-linter` in CI | PDF |
| Observability | JSON logs, OpenTelemetry traces/metrics, Sentry errors; monitor latency, errors, queue age, job failures, source failures, cost; alerts on login spikes, authorisation failures, job backlog, budget use | PDF |
| Accessibility | Text labels for status, visible focus, ≥ 44 px touch targets, ≥ 4.5:1 contrast; responsive desktop and phone journey | PDF dashboard |
| Cost control | Per-user and per-day LLM budgets; page hashing and caching; rate limits; cost logging on every call | PDF |
| Portability | Docker Compose local stack; managed container platform or single host production; S3-compatible object storage; PostgreSQL + Redis | PDF |

## 7. Assumptions (from the PDF — require approval)

| ID | Assumption | Impact if changed |
|---|---|---|
| **A1** | "Fully funded" means official evidence of full tuition and living support. Other benefits are recorded but not required. | Changes verification & funding status rules, matching, tests. |
| **A2** | Version 1 has one real user (the owner), but every owned record is scoped to a user. | If multi-user at launch, no schema change; only ops/auth hardening and rate/quota tuning. |
| **A3** | Interface is English only. Users are adults. | Localization and age-gating/consent would be added. |
| **A4** | One LLM provider at first, behind an adapter. The owner supplies the LLM API key and a web search API key. | If platform-provided keys are required, add billing/quota and key management. |
| **A5** | Portal accounts are created and signed into by the student. The platform never stores portal passwords. | Storing portal credentials would materially change security model and is not recommended. |

## 8. PDF requirement coverage summary

| Requirement area | PDF coverage | Notes |
|---|---|---|
| Vision, workflow, statuses, approval rules | Complete | Sections 1, 5 |
| Modular monolith modules | Consolidated into 11 modules (requirements list 17 concerns) | Mapping in 02 §4; no functional gap |
| Separate workers (Celery + Redis + Beat) | Complete | Section 2, 11 |
| Chrome extension MV3 | Complete | Section 7 |
| AI agents (10) | Complete | Section 4; Profile/Notification/Tracking are deterministic (no LLM) |
| Database & isolation | Complete (36 tables) | Small additions proposed: `one_time_tokens`, `portal_policies`, `research_interests` (12 §4) |
| API | Representative endpoints | Elaborated to all domains in 05 |
| Security & privacy | Threat table + privacy notes | Elaborated in 07 |
| Deployment | Local + production model, RPO/RTO | Elaborated in 08 |
| Roadmap | 10 phases | Mapped to the required 12 phases in 10 |
| Testing | 6 levels | Preserved in 10 §4 |
| Decision records | 8 decisions | Expanded as ADRs in 11 |

## 9. Related documents

- [02 — System architecture](02-system-architecture.md)
- [03 — System diagrams](03-system-diagrams.md)
- [04 — Database design](04-database-design.md)
- [05 — API design](05-api-design.md)
- [06 — AI agent architecture](06-ai-agent-architecture.md)
- [07 — Security and privacy](07-security-and-privacy.md)
- [08 — Deployment architecture](08-deployment-architecture.md)
- [09 — Project structure](09-project-structure.md)
- [10 — Development roadmap](10-development-roadmap.md)
- [11 — Architecture decisions](11-architecture-decisions.md)
- [12 — Risks and open questions](12-risks-and-open-questions.md)
