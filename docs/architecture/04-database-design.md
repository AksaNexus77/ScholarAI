# 04 — Database Design

> **Status:** Phase 1 architecture baseline — draft for approval.
> **Primary reference:** PDF §6 (table, constraints/indexes, approval rules) and Diagram 5. Items marked **Proposed** are not in the PDF table list and require approval (summarized in §9 and [12 — Risks and open questions](12-risks-and-open-questions.md)).

## 1. Conventions

| Convention | Rule |
|---|---|
| Database | PostgreSQL (full-text search for catalogue; JSONB for extracted data, rules, criteria, metadata). |
| Primary keys | Every table has `id uuid PRIMARY KEY` (generated UUID). |
| Timestamps | Every table has `created_at timestamptz NOT NULL DEFAULT now()`; mutable tables add `updated_at timestamptz NOT NULL`. Business timestamps (`deadline_at`, `expires_at`, `verified_at`, `fetched_at`) are `timestamptz` unless date-only by nature. |
| Foreign keys | Named `<entity>_id`; declared as real FK constraints. Child rows of owned aggregates use **composite ownership keys**, e.g. `(application_id, user_id) REFERENCES applications(id, user_id)`, so a child can never point at another user's parent. |
| Naming | `snake_case`, plural tables, singular column names; enum-like columns are lowercase `snake_case` codes (display labels live in the UI/API). |
| Enum enforcement | Native PostgreSQL enums or `CHECK` constraints (proposed: `CHECK` for easy evolution with Alembic; exact mechanism is an implementation choice). |
| Money | `numeric` + ISO 4217 `currency`; never floats. |
| Ownership | Every user-owned table carries `user_id uuid NOT NULL REFERENCES users(id)` and has **PostgreSQL row-level security (RLS)** enabled. Shared catalogue tables have no `user_id`. |
| Soft delete | Only `student_documents.deleted_at` (PDF). Applications/versions/approvals/audit are never deleted; account deletion purges personal rows and files. |
| Immutability | `application_versions`, `application_fields`, `application_documents`, `audit_logs`, `agent_logs` are append-only; `application_versions` content updates are blocked by trigger (PDF). |
| Timestamps vs time zones | Store UTC instants in `timestamptz`; store the scholarship cycle's source time zone separately in `scholarship_cycles.timezone`. |
| Migration tool | Alembic; reviewed in pull requests; expand-then-contract; tested on an empty database and on the previous release (PDF). |

### 1.1 Ownership classes

| Class | Tables | Isolation |
|---|---|---|
| **User-owned** (`user_id NOT NULL`, RLS) | `user_roles`, `user_sessions`, `one_time_tokens`*, `student_profiles`, `academic_records`, `language_qualifications`, `skills`, `experiences`, `preferred_fields`, `student_documents`, `document_versions`, `eligibility_assessments`, `scholarship_matches`, `applications`, `application_versions`, `application_fields`, `application_documents`, `application_approvals`, `submission_records`, `browser_connections`, `browser_commands`, `agent_workflows`, `agent_tasks`, `agent_logs`, `notifications`, and `users` itself (keyed by `id = app.user_id`) | RLS policy `user_id = current_setting('app.user_id')::uuid`; app sets `app.user_id` per transaction from the authenticated session/extension token/workflow context. |
| **Shared catalogue** (read for students; write via `scholarships`/admin) | `roles`, `academic_fields`, `scholarships`, `scholarship_cycles`, `scholarship_sources`, `scholarship_claims`, `scholarship_fields`, `scholarship_requirements`, `scholarship_funding`, `portal_policies`* | No RLS; writes only through owning module services with elevated catalogue functions; no user PII. |
| **System / operational** (no user data, restricted role) | `outbox`, `audit_logs` (contains actor IDs, restricted read; append-only), `agent_logs` (RLS on `user_id`, append-only) | Separate DB role privileges; app role cannot UPDATE/DELETE `audit_logs`. |

\* Proposed addition — see §9.

**RLS illustration** (design intent, not a migration):

```sql
ALTER TABLE applications ENABLE ROW LEVEL SECURITY;
CREATE POLICY applications_owner ON applications
  USING (user_id = current_setting('app.user_id', true)::uuid)
  WITH CHECK (user_id = current_setting('app.user_id', true)::uuid);
```

- The **application role** is subject to RLS (no `BYPASSRLS`). Workers set `app.user_id` to the workflow's owner for every transaction. Scheduled system jobs operate only on shared catalogue or iterating per-user contexts, never cross-user bulk reads of private content.
- Migrations run under a separate owner/migration role.
- API repositories always filter by `user_id` as well (defense in depth); another user's record returns **404**.
- Cross-user access is tested with a two-user test suite at integration level (PDF).

## 2. Entity catalogue

### 2.1 Identity and access

| Table | Columns (main) | Constraints / indexes | Notes |
|---|---|---|---|
| `users` | `id`, `email`, `password_hash`, `status`, `email_verified_at`*, timestamps | `UNIQUE (lower(email))`; `status` check `pending_verification / active / disabled / deletion_pending`* | Account root. Argon2id hash (see 07). |
| `roles` | `id`, `name`, timestamps | `UNIQUE (name)`; seed `student`, `admin`* | No user data. |
| `user_roles` | `id`, `user_id`, `role_id`, `created_at` | `UNIQUE (user_id, role_id)`; indexes on both FKs | Owned; `user_id` RLS. |
| `user_sessions` | `id`, `user_id`, `token_hash`, `expires_at`, `revoked_at`, `created_at` | `UNIQUE (token_hash)`; index `(user_id, revoked_at)` | Server-side session; rotating sessions; only token hash stored. |
| `one_time_tokens`* | `id`, `user_id`, `purpose`, `token_hash`, `expires_at`, `consumed_at`, `created_at` | `purpose IN ('email_verification','password_reset')`; `UNIQUE (token_hash)`; index `(user_id, purpose, expires_at)` | **Proposed** to satisfy email verification and password reset requirements. Hash only; single use; short TTL. |

### 2.2 Student profile, academic records, languages, professional information, fields

| Table | Columns (main) | Constraints / indexes | Notes |
|---|---|---|---|
| `student_profiles` | `id`, `user_id`, `name`, `nationality`, `residence`, `contact`, `dob`, `address`, `research_interests`*, timestamps | `UNIQUE (user_id)` | One profile per student. Email is read from `users` via `identity` public interface (not duplicated). |
| `academic_records` | `id`, `user_id`, `level`, `institution`, `department`, `major`, `grade`, `scale`, `year`, `is_current`*, timestamps | `CHECK (grade IS NULL OR (grade >= 0 AND scale > 0 AND grade <= scale))`; index `(user_id)` | `level` e.g. `bachelors`, `masters`, `other`. Grades on different scales are never guessed; incomparable comparisons yield **Unknown** in assessment. |
| `language_qualifications` | `id`, `user_id`, `test`, `scores`, `taken_on`, `expires_on`, `document_id`, timestamps | `test IN ('ielts','toefl','pte','duolingo','other')`; index `(user_id, expires_on)`; composite FK `(document_id, user_id)` → `student_documents(id, user_id)` | `scores` JSONB (overall + subscores). `document_id` nullable (uploads optional). Expiry drives requirement state and reminders. |
| `skills` | `id`, `user_id`, `name`, `created_at` | `UNIQUE (user_id, name)` | Simple list. |
| `experiences` | `id`, `user_id`, `kind`, `title`, `organisation`, `start_date`, `end_date`, `detail`, timestamps | `kind IN ('work','internship','project','leadership','volunteer','publication','award','other')`*; index `(user_id, kind)` | PDF says `kind` covers work, project, publication, award and others; the explicit list covers brief §3. |
| `academic_fields` | `id`, `parent_id`, `level`, `name`, timestamps | `level IN ('category','discipline','specialization','sub_specialization')`; `UNIQUE (parent_id, name) NULLS NOT DISTINCT`; index `(parent_id)`; self-FK `parent_id → academic_fields(id)` | Shared taxonomy: **Category → Discipline → Specialization → Sub-specialization**. Domain invariant: `category` has `parent_id NULL`; each child level's parent is one level up. |
| `preferred_fields` | `id`, `user_id`, `field_id`, `custom_text`, timestamps | `CHECK ((field_id IS NOT NULL) <> (custom_text IS NOT NULL))`; partial `UNIQUE (user_id, field_id) WHERE field_id IS NOT NULL`; partial `UNIQUE (user_id, lower(custom_text)) WHERE custom_text IS NOT NULL`; composite FK `(field_id)` + ownership via `user_id` | Student-selected preferences only. AI suggestions never write this table without an explicit student action. |

### 2.3 Documents

| Table | Columns (main) | Constraints / indexes | Notes |
|---|---|---|---|
| `student_documents` | `id`, `user_id`, `category`, `current_version_id`, `deleted_at`, timestamps | `category` check (16 categories, see §3.3); index `(user_id, category)`; `UNIQUE (id, user_id)`; composite FK `(current_version_id, user_id)` → `document_versions(id, user_id)` (deferrable at creation) | Document is optional; nothing here is required to use profiles/matching. `deleted_at` soft delete until purge. |
| `document_versions` | `id`, `document_id`, `user_id`, `number`, `file_name`*, `storage_key`, `sha256`, `mime`, `size`, `extracted`, `expires_on`, `scan_state`, timestamps | `UNIQUE (document_id, number)`; `UNIQUE (id, user_id)`; `UNIQUE (storage_key)`; index `(user_id, expires_on)`; `CHECK (number > 0 AND size > 0)` | Content fields immutable; processing fields (`scan_state`, `extracted`, `expires_on`) are written by the worker state machine. Replacement adds `number + 1` and updates `current_version_id`; old versions stay for history. |

**Upload pipeline states (`scan_state`, proposed):** `pending → scanning → clean | infected | failed`; extraction state stored inside `extracted` (or a sibling field) with `pending / done / failed / skipped_no_consent`. A version is usable only when `scan_state = 'clean'`.

### 2.4 Scholarships and verification

| Table | Columns (main) | Constraints / indexes | Notes |
|---|---|---|---|
| `scholarships` | `id`, `name`, `organisation`, `country`, `degree_level`, `official_url`, timestamps | `CHECK (degree_level = 'masters')`; `UNIQUE (organisation, name)` | Programme/family of awards. Masters only. |
| `scholarship_cycles` | `id`, `scholarship_id`, `intake`, `deadline_at`, `timezone`, `apply_url`, `funding_status`, `verified_at`, `revision`, timestamps | `UNIQUE (scholarship_id, intake)`; index `(funding_status, deadline_at)`; index `(deadline_at)` for sweeps; `revision integer NOT NULL DEFAULT 1`; `CHECK (funding_status IN (...5 values))`; `CHECK (funding_status <> 'verified_fully_funded' OR verified_at IS NOT NULL)` | Each yearly intake is a separate cycle with its own deadline, rules, funding, sources. Deadlines live on cycles (no separate deadlines table). `revision` increments whenever verified facts/rules change; used to detect stale assessments and void approvals. |
| `scholarship_sources` | `id`, `cycle_id`, `url`, `official`, `fetched_at`, `content_hash`, `snapshot_key`, `created_at` | index `(cycle_id)` | One row per fetched source page/snapshot. `official` true only for allowlisted official domains (university, government, official program). Snapshot stored in object storage. |
| `scholarship_claims` | `id`, `cycle_id`, `source_id`, `kind`, `value`, `quote`, timestamps | index `(cycle_id, kind)`; `CHECK (quote <> '')` | Every important fact is a claim backed by a verbatim quote on a stored snapshot. Kinds include funding, deadline, nationality, academic eligibility, language requirement, required document, field, prerequisite. A claim whose quote is not on the page is rejected before persistence. |
| `scholarship_fields` | `id`, `scholarship_id`, `field_id`, `created_at` | `UNIQUE (scholarship_id, field_id)` | Eligible academic fields of the scholarship (term-level or leaf-level tags). |
| `scholarship_requirements` | `id`, `cycle_id`, `kind`, `rule`, `mandatory`, `claim_id`, timestamps | `kind IN ('eligibility','nationality','language','documents')`; index `(cycle_id)`; FK `claim_id → scholarship_claims(id)` nullable | Covers eligibility, nationality, language, and documents. Admission prerequisites are recorded as `kind='eligibility'` with a rule flag (PDF: "recorded as a prerequisite"). `rule` is structured JSONB evaluated by deterministic code; `mandatory` distinguishes required vs optional items. |
| `scholarship_funding` | `id`, `cycle_id`, `benefit`, `coverage`, `amount`, `currency`, `claim_id`, timestamps | `UNIQUE (cycle_id, benefit)`; FK `claim_id` nullable | A1: `verified_fully_funded` requires claims for full tuition **and** full living support from an official source for the current cycle. Other benefits are recorded but not required for the A1 definition. |

### 2.5 Assessment and matching

| Table | Columns (main) | Constraints / indexes | Notes |
|---|---|---|---|
| `eligibility_assessments` | `id`, `user_id`, `cycle_id`, `result`, `criteria`, `input_hash`, timestamps | index `(user_id, cycle_id)`; `result IN ('eligible','ineligible','unknown')`*; `input_hash char(64)` | `criteria` JSONB = per-requirement outcomes (`pass`/`fail`/`unknown`), reasons, and missing items (need + state). `input_hash` = hash of profile snapshot + document versions + cycle revision; a newer assessment supersedes older ones. Unknown is never pass. |
| `scholarship_matches` | `id`, `user_id`, `assessment_id`, `score`, `reasons`, timestamps | `UNIQUE (user_id, assessment_id)`; index `(user_id, score DESC)`; composite FK `(assessment_id, user_id)` → `eligibility_assessments(id, user_id)` | `score` + JSONB reasons including preferred-field alignment and any AI field suggestions (suggestions are informational; never auto-applied). |

### 2.6 Applications, versions, approvals, submissions

| Table | Columns (main) | Constraints / indexes | Notes |
|---|---|---|---|
| `applications` | `id`, `user_id`, `cycle_id`, `status`, timestamps | `UNIQUE (user_id, cycle_id)`; `UNIQUE (id, user_id)`; index `(user_id, status)`; `status` check (12 values, §3.4) | One application per student per cycle. Carries the current status; history is reconstructed from append-only audit entries. |
| `application_versions` | `id`, `application_id`, `user_id`, `number`, `hash`, `destination`, `created_at` | `UNIQUE (application_id, number)`; `UNIQUE (id, user_id)`; index `(application_id, number DESC)`; `hash char(64)`; triggers block UPDATE/DELETE | Immutable snapshot. `hash` = SHA-256 over canonical answers, document checksums, declarations, destination (PDF approval rule 1). `destination` JSONB = `{origin, apply_url, portal_name, policy}` bound to the extension. |
| `application_fields` | `id`, `version_id`, `user_id`, `key`, `label`, `value`, `origin`, `created_at` | `UNIQUE (version_id, key)`; composite FK `(version_id, user_id)` → `application_versions(id, user_id)`; `origin IN ('profile','ai_draft','student_edited','system')`*; immutable | One row per form answer/declaration question. Legal declarations are values of `origin='student'` ticked by the student; never generated by AI. |
| `application_documents` | `id`, `version_id`, `user_id`, `document_version_id`, `requirement_id`, `created_at` | composite FKs `(version_id, user_id)` → `application_versions(id, user_id)` and `(document_version_id, user_id)` → `document_versions(id, user_id)`; `UNIQUE (version_id, document_version_id, requirement_id) NULLS NOT DISTINCT`; immutable | Binds exact document versions (and checksums) to the application version. |
| `application_approvals` | `id`, `version_id`, `user_id`, `hash`, `expires_at`, `consumed_at`, `voided_at`, `void_reason`*, `created_at` | composite FK `(version_id, user_id)` → `application_versions(id, user_id)`; **partial unique** `(version_id) WHERE consumed_at IS NULL AND voided_at IS NULL`; `CHECK (expires_at > created_at AND expires_at <= created_at + interval '24 hours')`; `UNIQUE (id, user_id)`; index `(user_id, created_at)` | "Approve & Apply" approves that hash only; single-use; 24-hour expiry. Only `consumed_at` and `voided_at` may transition once; all other columns immutable. |
| `submission_records` | `id`, `approval_id`, `user_id`, `state`, `reference`, `receipt_key`, timestamps | `UNIQUE (approval_id)`; composite FK `(approval_id, user_id)` → `application_approvals(id, user_id)`; `state IN ('confirmed','unconfirmed')`*; index `(user_id, created_at)` | At most one submission attempt per approval. Recognised confirmation → `confirmed` + reference + receipt object key; unclear/absent → `unconfirmed` (**Submission Unconfirmed**). Never auto-retried. |

### 2.7 Browser connections and commands

| Table | Columns (main) | Constraints / indexes | Notes |
|---|---|---|---|
| `browser_connections` | `id`, `user_id`, `device`, `token_hash`, `last_seen_at`, `revoked_at`, timestamps | index `(user_id)`; `UNIQUE (token_hash)`*; `UNIQUE (id, user_id)` | Paired extension instance. Only token hash stored. Revocation sets `revoked_at` immediately. |
| `browser_commands` | `id`, `connection_id`, `application_id`, `user_id`, `seq`, `kind`, `payload`, `state`, `expires_at`, timestamps | `UNIQUE (application_id, seq)`; composite FKs `(connection_id, user_id)` → `browser_connections(id, user_id)` and `(application_id, user_id)` → `applications(id, user_id)`; `kind IN ('inspect','fill','select','attach','next','readback','submit')`; `state IN ('pending','delivered','completed','failed','expired','cancelled')`*; index `(connection_id, state, seq)` | Server-side resumable command queue. Commands expire if the browser is closed; ordering per application via `seq`; origin allowlist comes from the version `destination`. |

### 2.8 AI workflows, tasks, logs

| Table | Columns (main) | Constraints / indexes | Notes |
|---|---|---|---|
| `agent_workflows` | `id`, `user_id`, `kind`, `status`, `idempotency_key`, `tokens`, `cost`, `created_at`, `updated_at`, `finished_at` | `UNIQUE (user_id, idempotency_key)`; index `(status, created_at)` | Persisted state machine for long-running work; owner-scoped. System sweeps use plain scheduled tasks or per-user workflows, not ownerless rows. |
| `agent_tasks` | `id`, `workflow_id`, `user_id`, `agent`, `status`, `idempotency_key`, `attempts`, `tokens`, `cost`, `error`, timestamps | `UNIQUE (workflow_id, idempotency_key)`; index `(status, created_at)`; composite FK `(workflow_id, user_id)` → `agent_workflows(id, user_id)`; `agent` in the 10 agent names | One row per agent step. Invalid output retried twice; status moves to review on third failure. |
| `agent_logs` | `id`, `task_id`, `user_id`, `attempt`, `level`, `event`, `data`, `tokens`, `cost`, `created_at` | composite FK `(task_id, user_id)` → `agent_tasks(id, user_id)`; index `(task_id, created_at)`; append-only | Redacted structured logs; no raw document text or secrets. |

### 2.9 Notifications, audit, outbox

| Table | Columns (main) | Constraints / indexes | Notes |
|---|---|---|---|
| `notifications` | `id`, `user_id`, `kind`, `ref`, `read_at`, `dedupe_key`, `created_at` | `UNIQUE (user_id, dedupe_key)`; index `(user_id, read_at, created_at DESC)`; `kind` check 7 kinds (§3.5) | Dashboard primary notification centre. `ref` JSONB holds entity ids/route parameters; text is rendered by the API. |
| `audit_logs` | `id`, `actor_id`, `actor_type`, `action`, `entity_type`, `entity_id`, `metadata`, `created_at` | index `(actor_id, created_at)`, `(entity_type, entity_id)`, `(created_at)`; append-only for app role (no UPDATE/DELETE grant); no `updated_at` | Append-only. Kept after account deletion **without personal data** (only pseudonymous/unlinked actor id or `deleted_user` marker, action, timestamps, non-personal metadata). |
| `outbox` | `id`, `event`, `payload`, `created_at`, `published_at` | index `(published_at) WHERE published_at IS NULL` | Stands alone (PDF note). Written in the same transaction as the state change; minimal IDs only. Dispatcher marks `published_at`. |

## 3. Status and enum reference

Single source of truth for names used across docs, API, and UI. Display labels are shown in parentheses.

### 3.1 Funding status (`scholarship_cycles.funding_status`)

| DB value | Display label |
|---|---|
| `verified_fully_funded` | Verified Fully Funded |
| `funding_needs_verification` | Funding Needs Verification |
| `not_fully_funded` | Not Fully Funded |
| `source_unavailable` | Source Unavailable |
| `deadline_expired` | Deadline Expired |

`verified_fully_funded` requires A1 evidence from an official domain for the current cycle. Deadlines are rechecked at 30, 14, 7, 3, and 1 days; expiry transitions to `deadline_expired`.

### 3.2 Document requirement status (two axes)

| Axis | Values | Where stored/derived |
|---|---|---|
| **Need** | `required`, `optional` | `scholarship_requirements.mandatory` (false → optional) and per-cycle rules |
| **State** | `available`, `missing`, `needs_verification`, `pending_review`, `expired` | Derived per requirement from student documents + extraction/review state; snapshot stored in `eligibility_assessments.criteria`; recomputed on upload/expiry/deletion and persisted on re-assessment |

The UI may show one combined badge (e.g. "Required · Missing") but the data model keeps Need and State separate (PDF refinement of the brief's flat status list).

### 3.3 Document categories (`student_documents.category`)

`academic_document`, `degree_certificate`, `transcript`, `enrollment_certificate`, `language_certificate`, `passport_identity`, `cv_resume`, `motivation_letter`, `statement_of_purpose`, `recommendation_letter`, `research_paper`, `research_proposal`, `publication`, `award_honor`, `internship_employment_certificate`, `other_supporting_document`.

### 3.4 Application status (`applications.status`)

`discovered`, `verified`, `matched`, `preparing`, `missing_information`, `ready_for_review`, `awaiting_approval`, `submitted`, `submission_unconfirmed`, `under_review`, `accepted`, `rejected`.

Transitions follow the state machine in [03 §7](03-system-diagrams.md). `under_review`, `accepted`, and `rejected` are entered by the student.

### 3.5 Notification kinds (`notifications.kind`)

`new_match`, `missing_document`, `missing_information`, `deadline_upcoming`, `application_update`, `ready_for_approval`, `browser_connection_problem`.

`dedupe_key` examples: `deadline:<cycle_id>:14d`, `gap:<application_id>:<requirement_id>:<state>`, `approval:<version_id>`, `browser:<connection_id>:revoked`.

### 3.6 Other proposed enums

| Field | Values |
|---|---|
| `academic_fields.level` | `category`, `discipline`, `specialization`, `sub_specialization` |
| `academic_records.level` | `bachelors`, `masters`, `other` |
| `experiences.kind` | `work`, `internship`, `project`, `leadership`, `volunteer`, `publication`, `award`, `other` |
| `language_qualifications.test` | `ielts`, `toefl`, `pte`, `duolingo`, `other` |
| `document_versions.scan_state` | `pending`, `scanning`, `clean`, `infected`, `failed` |
| `eligibility_assessments.result` | `eligible`, `ineligible`, `unknown` |
| `portal_policies.policy` | `allowed`, `manual_only`, `unknown` |
| `browser_commands.state` | `pending`, `delivered`, `completed`, `failed`, `expired`, `cancelled` |
| `agent_workflows.status` / `agent_tasks.status` | `queued`, `running`, `waiting_human`, `succeeded`, `failed`, `cancelled` |
| `submission_records.state` | `confirmed`, `unconfirmed` |
| `application_fields.origin` | `profile`, `ai_draft`, `student_edited`, `system` |
| `roles.name` seed | `student`, `admin` |

## 4. Application versioning, approval, and audit history

This is the most safety-critical part of the schema (PDF §5 approval rules).

### 4.1 Version lifecycle

1. **Drafting:** preparation edits happen in a staging working copy held by the `applications` aggregate/workflow; only complete snapshots are persisted as immutable `application_versions`. When a version is saved (`number = max + 1`), its `application_fields` and `application_documents` rows are written in the same transaction.
2. **Hash input (canonical JSON, sorted keys, UTF-8):**
   - `answers`: all `application_fields` `(key, value)` including legal declaration fields and their student-ticked booleans;
   - `documents`: all `application_documents` with `(document_version_id, sha256, requirement_id)`;
   - `declarations`: the declaration set and student tick states;
   - `destination`: `{origin, apply_url, portal_name, policy}`.
   - `hash = SHA-256(canonical_json)`. The hash is stored on `application_versions.hash`.
3. **Immutability:** trigger rejects `UPDATE`/`DELETE` on `application_versions`, `application_fields`, `application_documents`; corrections create a new version. The previous version remains queryable for audit.
4. **Approval:** student clicks **Approve & Apply** with a fresh sign-in; API confirms the version is the latest complete version, the submitted hash matches, legal declarations were ticked by the student in this review, and no live approval exists. It inserts `application_approvals(version_id, user_id, hash, expires_at = now() + 24h)`. Partial unique index guarantees one live approval per version.
5. **Consumption:** submit grant consume step atomically sets `consumed_at` only if `consumed_at IS NULL AND voided_at IS NULL AND expires_at > now()` and the version hash still matches. Single use.
6. **Voiding:** `voided_at` + `void_reason` set when any material input changes or readback mismatches. The application returns to `preparing` (or `missing_information`) and the student must review and approve a new version.

### 4.2 Material changes that void approval

| Change | Detection | Effect |
|---|---|---|
| Student edits answers/fields in a new version | New version created; previous version is no longer latest | Old approval voided; app returns to `ready_for_review`/`preparing`; re-approval required |
| Profile fact change (personal/academic/language/experience/skills) | `profile.updated` / `academic_record.changed` / `language_qualification.changed` | Void live approvals for that user (`void_reason = 'profile_changed'`); re-assess |
| Preferred fields change | `preferred_fields.updated` | Does not alter an application version unless it changes an answer; matching re-runs for future recommendations |
| Document replaced/deleted/expired; new version uploaded | `document.version_added`, `document.deleted`, `document.expired` | Void approvals whose `application_documents` reference an affected document or requirement; re-assess |
| Scholarship rules/facts change | `scholarship.cycle_verified` with `revision` increment | Void live approvals for that cycle (`void_reason = 'scholarship_rules_changed'`); re-assess |
| Destination/portal policy change | New version destination hash or policy change to `manual_only`/`unknown` | Old approval voided; manual path if automation forbidden |
| Readback differs from approved form | Extension reports readback; server compares canonical form values to approved version | Void approval; return to preparation; never submit |
| Approval expiry (24 h) or session freshness | Server clock check at grant/consume time | Approval unusable; treated as expired; student re-approves |
| Legal declaration not ticked by student | Version completeness check at approval creation | `422`; approval not created |

### 4.3 Audit trail (append-only `audit_logs`)

Every entry contains `actor_type` (`student`, `admin`, `system`, `extension`), `actor_id` where applicable, `action`, `entity_type`, `entity_id`, non-personal `metadata`, `created_at`.

| Action | Trigger | Key metadata (no PII) |
|---|---|---|
| `application.status_changed` | Any status transition | `from`, `to`, `reason_code`, `version_id`? |
| `application.version_created` | New immutable version | `application_id`, `version_id`, `number`, `hash` |
| `application.approval_created` | Student approves | `approval_id`, `version_id`, `hash`, `expires_at`, `fresh_sign_in` |
| `application.approval_voided` | Material change / readback mismatch | `approval_id`, `version_id`, `reason_code` |
| `application.approval_consumed` | Submit grant consumed | `approval_id`, `version_id`, `consumed_at` |
| `browser.submit_granted` / `browser.submit_denied` | Grant check result | `application_id`, `version_id`, `approval_id`, `reason_code` |
| `application.submission_confirmed` / `application.submission_unconfirmed` | Result of submit | `submission_record_id`, `approval_id`, `receipt_key` present/absent, `reference` (portal reference is not sensitive) |
| `student.status_update` | Student sets Under Review / Accepted / Rejected | `application_id`, `to` |
| `document.version_added` / `document.deleted` | Document actions | `document_id`, `version_id`, checksum, category |
| `scholarship.cycle_verified` / `scholarship.claim_conflict` | Verification | `cycle_id`, `revision`, `claim_id` |
| `auth.login_succeeded` / `auth.login_failed` / `auth.session_revoked` | Security events | `user_id` or hashed identifier, `reason_code`, IP hash (optional) |
| `extension.paired` / `extension.revoked` | Browser connection | `connection_id`, `device_label` (student-supplied, low sensitivity) |
| `account.deletion_requested` / `account.deleted` | Privacy lifecycle | pseudonymous actor marker, `deleted_at` |

**Retention:** audit entries are kept after account deletion without personal data; a periodic/transformation job removes or replaces any residual identifiers (email, names, IPs) with pseudonymous markers. No document contents, form answers, or secrets in audit metadata.

### 4.4 Approval-chain ER diagram (with attributes)

```mermaid
erDiagram
  APPLICATIONS ||--o{ APPLICATION_VERSIONS : snapshots
  APPLICATION_VERSIONS ||--o{ APPLICATION_FIELDS : contains
  APPLICATION_VERSIONS ||--o{ APPLICATION_DOCUMENTS : attaches
  APPLICATION_VERSIONS ||--o{ APPLICATION_APPROVALS : approved
  APPLICATION_APPROVALS ||--o| SUBMISSION_RECORDS : produces
  USERS ||--o{ ONE_TIME_TOKENS : uses

  APPLICATION_VERSIONS {
    uuid id PK
    uuid application_id FK
    uuid user_id FK
    int number
    text hash
    jsonb destination
    timestamptz created_at
  }
  APPLICATION_APPROVALS {
    uuid id PK
    uuid version_id FK
    uuid user_id FK
    text hash
    timestamptz expires_at
    timestamptz consumed_at
    timestamptz voided_at
    text void_reason
  }
  SUBMISSION_RECORDS {
    uuid id PK
    uuid approval_id FK
    uuid user_id FK
    text state
    text reference
    text receipt_key
  }
  ONE_TIME_TOKENS {
    uuid id PK
    uuid user_id FK
    text purpose
    text token_hash
    timestamptz expires_at
    timestamptz consumed_at
  }
  PORTAL_POLICIES {
    uuid id PK
    text origin
    text policy
    timestamptz reviewed_at
  }
```

## 5. Entity-relationship diagram (PDF Diagram 5)

```mermaid
erDiagram
  users ||--o{ user_roles : has
  roles ||--o{ user_roles : grants
  users ||--o{ user_sessions : opens
  users ||--o| student_profiles : has
  users ||--o{ academic_records : has
  users ||--o{ language_qualifications : has
  users ||--o{ skills : has
  users ||--o{ experiences : has
  users ||--o{ preferred_fields : picks
  academic_fields ||--o{ academic_fields : parent
  academic_fields |o--o{ preferred_fields : selected
  users ||--o{ student_documents : owns
  student_documents ||--o{ document_versions : versions
  student_documents |o--o{ language_qualifications : proves
  scholarships ||--o{ scholarship_cycles : intakes
  scholarships ||--o{ scholarship_fields : covers
  academic_fields ||--o{ scholarship_fields : tags
  scholarship_cycles ||--o{ scholarship_sources : cites
  scholarship_sources ||--o{ scholarship_claims : supports
  scholarship_cycles ||--o{ scholarship_requirements : sets
  scholarship_cycles ||--o{ scholarship_funding : offers
  users ||--o{ eligibility_assessments : has
  scholarship_cycles ||--o{ eligibility_assessments : assessed
  eligibility_assessments ||--o| scholarship_matches : ranks
  users ||--o{ applications : makes
  scholarship_cycles ||--o{ applications : receives
  applications ||--o{ application_versions : snapshots
  application_versions ||--o{ application_fields : contains
  application_versions ||--o{ application_documents : attaches
  document_versions ||--o{ application_documents : used
  application_versions ||--o{ application_approvals : approved
  application_approvals ||--o| submission_records : produces
  users ||--o{ browser_connections : pairs
  browser_connections ||--o{ browser_commands : executes
  applications ||--o{ browser_commands : drives
  agent_workflows ||--o{ agent_tasks : contains
  agent_tasks ||--o{ agent_logs : records
  users ||--o{ notifications : receives
  users |o--o{ audit_logs : acts
```

**Notes (PDF):** the `outbox` table stands alone. Deadlines are stored on scholarship cycles. `scholarship_requirements.claim_id` and `scholarship_funding.claim_id` link back to `scholarship_claims` (omitted from the PDF diagram to avoid clutter). `notifications`, `agent_*`, `outbox`, `portal_policies`, and `one_time_tokens` have no user-facing relationship lines except as shown/described.

## 6. Key invariants, constraints, and indexes (consolidated)

| Area | Invariant | Enforcement |
|---|---|---|
| Accounts | Email unique case-insensitively; one profile per user | `UNIQUE (lower(email))`; `UNIQUE (user_id)` on `student_profiles` |
| RBAC | Unique role names; unique user-role pairs | Unique constraints; role names seeded |
| Sessions/tokens | Only hashes stored; unique token hashes; single-use/expiry | Unique indexes; app checks `expires_at`/`consumed_at`/`revoked_at` |
| Grades | `0 ≤ grade ≤ scale`, `scale > 0` (or null = unknown) | Check constraint; cross-scale comparisons in code return Unknown |
| Fields | Exactly one of `field_id` / `custom_text`; no duplicate preference per user; taxonomy siblings unique | Check + partial unique indexes; `NULLS NOT DISTINCT` on taxonomy |
| Documents | Version numbers unique per document; immutable content; ownership kept on `current_version_id` and language FK | Unique + composite FK + trigger |
| Scholarships | Masters only; one cycle per intake; one funding benefit row per cycle; one field tag per pair | Check + unique constraints |
| Evidence | Every important fact has a claim with non-empty quote; `verified_at` set iff fully funded verified | Schema checks + application invariant (`scholarships`/`verification` services); review queue |
| Deadline | Time zone preserved; missing source time zone → early UTC+14 + warning | Application rule; recheck schedule |
| Assessments | Unknown never pass; one match per assessment; unique user+cycle application | Check + unique constraints; deterministic rule engine |
| Versioning | Immutable versions; unique number per application; hash = SHA-256 over canonical payload | Trigger + unique + app hash validation |
| Approval | One live approval per version (partial unique), hash equals version hash, expiry ≤ 24 h, single use, tied to user | Partial unique + composite FK + check + transactional consume |
| Submission | At most one submission record per approval; state confirmed/unconfirmed | `UNIQUE (approval_id)` |
| Commands | Per-application sequence unique; allowed command kinds only; owner + connection consistent | Unique + check + composite FKs |
| Idempotency | Unique idempotency key per workflow/task | Unique constraints |
| Notifications | Deduplicated per user and `dedupe_key` | Unique constraint |
| Audit/logs | Append-only for app role | Revoked UPDATE/DELETE privileges; triggers where needed |
| Outbox | Unpublished rows discoverable | Partial index `WHERE published_at IS NULL` |

## 7. Proposed schema additions (beyond the PDF table list)

| Addition | Reason | Related requirement |
|---|---|---|
| `one_time_tokens` table (+ `users.email_verified_at`*, user status values) | PDF does not list tables/endpoints for email verification or password reset; brief §3 requires both. | FR-AUTH-1, FR-AUTH-3 |
| `portal_policies` table (`origin` unique, `policy` in `allowed / manual_only / unknown`, `notes`, `reviewed_at`, timestamps) | PDF risk response requires a **per-portal policy flag** with manual mode when forbidden or unclear, but the PDF schema lists no table/column. Default `unknown` → manual mode. | FR-BROWSER-6, PDF §0 risk table, §7 |
| `student_profiles.research_interests` (text or text[]) | Brief §3 lists research interests; PDF profile columns omit it. | FR-PROFILE-3 |
| Minor columns: `academic_records.is_current`, `document_versions.file_name`, `application_approvals.void_reason`, `agent_tasks.attempts/error`, `users.email_verified_at` | Needed to represent current degrees, display filenames, record void reasons, and track agent retries/errors. | Operational completeness |
| `browser_connections.token_hash UNIQUE` | Token lookup by hash must resolve one connection. | FR-BROWSER-1 |
| `application_versions.destination` structure | PDF names the column; binding the extension to the application's origin requires a structured value (`origin`, `apply_url`, `portal_name`, `policy`). | FR-BROWSER-4, approval rule 3 |
| `portal_policies` attached logically (no FK) to destination origin | Policies are per origin, not per row; checked when planning/executing commands. | FR-BROWSER-6 |

All other tables and core columns match the PDF §6 list.

## 8. Migrations, data lifecycle, and retention

- **Alembic migrations:** one linear history in `apps/api/migrations/versions`; reviewed in PRs; **expand → migrate/backfill → contract** for breaking changes; tested on an empty database and on the previous release (PDF).
- **Safety:** destructive migrations (drop column/table) require a prior expand release and explicit approval; production backups/PITR before release; new indexes on large tables created concurrently where supported.
- **RLS:** enabled in the same migration that creates each owned table; policy tests run in CI with two users.
- **Account deletion (PDF + brief):** purge files from object storage, delete personal rows (profile, records, qualifications, skills, experiences, preferred fields, documents/versions, assessments, matches, applications/versions/approvals/submissions, browser connections/commands, agent workflows/tasks/logs with personal data, notifications, one-time tokens, sessions). Audit rows are retained without personal data. Backups containing deleted data age out **within 30 days**; restore procedures must re-apply deletions if a backup is restored inside that window (runbook item).
- **Data export:** assemble the student's personal data (profile, records, documents metadata/links, applications) via public interfaces; excludes other users' data, secrets, and internal security logs.
- **Document retention on delete:** deleting a document soft-deletes (`deleted_at`) and removes current pointer; versions and storage objects are purged by lifecycle job (or immediately on hard delete), with signed URLs invalidated.
- **Source snapshots:** shared catalogue data; retained for verification evidence; no user personal data.

## 9. Data classification (summary)

| Class | Examples | Handling |
|---|---|---|
| Public catalogue | scholarship names, official URLs, countries, deadlines, requirements | Shared; integrity + provenance critical |
| Personal data | profile, academic records, languages, experiences, preferences, applications | User-owned; RLS; export/delete rights |
| Sensitive personal documents | transcripts, passports/IDs, language certificates, recommendation letters, drafts | Private object storage; signed short-lived URLs; consent for LLM processing; admin cannot open by default |
| Authentication secrets | password hashes, session/token hashes, pairing codes | Hashed at rest; never logged; rotation/revocation |
| Operational / audit | audit logs, agent logs, outbox, workflow status | Append-only/restricted; redacted; no document content |
