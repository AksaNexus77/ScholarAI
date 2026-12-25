# 05 — API Design

> **Status:** Phase 1 architecture baseline — draft for approval.
> **Primary reference:** PDF §9 (conventions, endpoint groups, representative endpoints) and §5 (approval rules). Endpoints marked **Proposed** extend the PDF's representative list to cover the full brief; limits marked **PDF** are fixed by the PDF, others are proposed defaults.

## 1. Conventions

| Aspect | Rule |
|---|---|
| Base path | `/api/v1` (PDF). Health/readiness probes live outside the business API (`/healthz`, `/readyz`). |
| Format | JSON UTF-8, `snake_case` field names, UUID strings, ISO-8601 UTC timestamps (`Z`), money as string/number + ISO 4217 currency. Multipart only for uploads. |
| Versioning | URL major version `/api/v1`. Additive changes only within v1; breaking changes require `/api/v2` with a migration window. |
| Web authentication | **HttpOnly, Secure, SameSite=Lax session cookie** issued at login; server-side sessions (not browser JWT — PDF decision). State-changing requests require `X-CSRF-Token` (token returned at login / `GET /auth/session`), validated with the session. |
| Extension authentication | Bearer token from pairing (`Authorization: Bearer <token>`); accepted **only** on `/api/v1/browser/*` endpoints (PDF). Stored as a hash server-side; revocable immediately. |
| Authorization | Roles `student`, `admin`. Every query is scoped to the caller; **another user's record returns 404** (not 403), so existence is not leaked (PDF). Admin access goes through admin endpoints; admins cannot open student documents by default. |
| Fresh sign-in | Approvals, account deletion, data export, and email change require a recent credential confirmation (proposed: `POST /auth/reauth` valid for 15 minutes; otherwise `403` with `code: "reauthentication_required"`). Missing/expired = 403, never silently downgraded. |
| Optimistic concurrency | Mutable resources expose an `ETag` (revision/version). Clients send `If-Match`; mismatch → `409 stale_version` (PDF error code). Endpoints tied to a specific immutable version use `version_id`/`hash` in the body. |
| Pagination | Cursor-based (`cursor` opaque, `limit` default 20, **max 100**), `sort`, named filters. List responses are **`{ "items": [...], "next_cursor": "..." }`** (`next_cursor: null` at end) (PDF). |
| Filtering / sorting | Named allow-listed parameters only; unknown filters/sort fields → `422`. Sort values are allow-listed enums (e.g., `deadline_at`, `-deadline_at`, `score`, `-score`, `created_at`, `-created_at`). |
| Errors | RFC 7807/9457 problem details (`Content-Type: application/problem+json`) with `type`, `title`, `status`, `detail`, `instance`, plus `code` and optional `errors[]`. Standard codes: `401`, `403`, `404`, `409` stale/conflict, `422` validation, `429` rate limited; uploads also `413`, `415`; async accepts return `202`. |
| Rate limiting | Per-user/per-connection/per-IP as documented in §5; exceeds → `429` with `Retry-After`. |
| Idempotency | Async/trigger endpoints (`POST /documents`, versions, `/workflows/discovery`, `/admin/cycles/{id}/verify`) accept `Idempotency-Key` (proposed); replays return the original result. Submit is never automatically retried. |
| Request validation | Pydantic schemas; strict types, enum checks, max lengths, reject unknown fields; business errors use stable machine-readable `code`. |
| Privacy in responses | No secrets, hashes of passwords/tokens, storage keys, LLM prompts, or other users' existence are ever returned. Signed download URLs are short-lived and per-request. |
| API contract | OpenAPI 3.1 spec generated from FastAPI lives in `packages/shared-contracts/openapi.json`; TypeScript types are generated from it for web and extension; command schemas are shared contracts. Contract tests fail CI on drift. |

### 1.1 Problem details example

```json
{
  "type": "https://scholarai.example/problems/stale-version",
  "title": "Stale version",
  "status": 409,
  "detail": "This application version is no longer current.",
  "instance": "/api/v1/applications/6f1c0d2e-6a0d-4a0b-9d0a-1f2e3b4c5d6e/approvals",
  "code": "stale_version",
  "errors": []
}
```

### 1.2 Validation error example

```json
{
  "type": "https://scholarai.example/problems/validation-error",
  "title": "Validation failed",
  "status": 422,
  "detail": "One or more fields are invalid.",
  "instance": "/api/v1/me/preferred-fields",
  "code": "validation_error",
  "errors": [
    { "field": "field_ids[0]", "code": "unknown_field", "message": "Academic field does not exist." }
  ]
}
```

## 2. Domain and endpoint catalogue

Auth column: **Public** (no session), **Student** (session cookie + CSRF), **Extension** (scoped bearer token), **Admin** (admin session + CSRF). All student endpoints are owner-scoped unless stated.

### 2.1 Authentication (`identity`)

| Method & path | Purpose | Auth |
|---|---|---|
| `POST /api/v1/auth/register` | Create account (pending email verification) | Public, rate-limited |
| `POST /api/v1/auth/email-verifications` | Resend verification email | Public, rate-limited |
| `POST /api/v1/auth/email-verifications/confirm` | Confirm email with single-use token | Public |
| `POST /api/v1/auth/login` | Sign in; issue session cookie + CSRF token | Public, **5/min (PDF)** |
| `POST /api/v1/auth/reauth` | Re-enter password for fresh sign-in window | Student |
| `POST /api/v1/auth/logout` | Revoke current session | Student |
| `GET /api/v1/auth/session` | Current user, roles, CSRF token, fresh-sign-in status | Student |
| `POST /api/v1/auth/password-resets` | Request password reset email | Public, rate-limited |
| `POST /api/v1/auth/password-resets/confirm` | Set new password with single-use token | Public |
| `POST /api/v1/auth/totp/enroll`, `/activate`, `/verify` | Optional TOTP | Student |
| `GET /api/v1/me/export` | Export own personal data (fresh sign-in) | Student + fresh sign-in |
| `DELETE /api/v1/me` | Delete own account and personal data (fresh sign-in) | Student + fresh sign-in |

> Email verification, password reset, export, and account deletion are **Proposed** endpoints to satisfy the brief; the PDF lists only `register`, `login`, `logout`.

### 2.2 Profile, academic records, professional information, languages (`profiles`)

| Method & path | Purpose | Auth |
|---|---|---|
| `GET /api/v1/me/profile` | Get personal + academic summary | Student |
| `PATCH /api/v1/me/profile` | Update personal fields and research interests | Student |
| `GET, POST /api/v1/me/academic-records` | List / add academic records | Student |
| `PATCH, DELETE /api/v1/me/academic-records/{id}` | Update / delete an academic record | Student |
| `GET, POST /api/v1/me/languages` | List / add language qualifications (scores, dates, expiry, optional document) | Student |
| `PATCH, DELETE /api/v1/me/languages/{id}` | Update / delete a language qualification | Student |
| `GET, POST /api/v1/me/skills` | List / add skills | Student |
| `DELETE /api/v1/me/skills/{id}` | Remove a skill | Student |
| `GET, POST /api/v1/me/experiences` | List / add experiences (work, internship, project, leadership, volunteer, publication, award, other) | Student |
| `PATCH, DELETE /api/v1/me/experiences/{id}` | Update / delete an experience | Student |

### 2.3 Preferred academic fields (`profiles`)

| Method & path | Purpose | Auth |
|---|---|---|
| `GET /api/v1/fields?q=&level=&parent_id=&cursor=&limit=` | Searchable taxonomy (Category → Discipline → Specialization → Sub-specialization) | Student |
| `GET /api/v1/me/preferred-fields` | List selected fields + custom texts | Student |
| `PUT /api/v1/me/preferred-fields` | Replace the full preference set atomically (add/remove/update) | Student |

AI field suggestions are returned as data in match/workflow results; they are applied **only** by the student calling `PUT /me/preferred-fields` (no silent mutation path).

### 2.4 Documents (`documents`)

| Method & path | Purpose | Auth |
|---|---|---|
| `GET /api/v1/documents?category=&status=&cursor=&limit=` | List own documents with derived state and latest version | Student |
| `POST /api/v1/documents` | Upload a new document (multipart `file` + `category`) → `202` | Student, **20/hour (PDF)** |
| `GET /api/v1/documents/{id}` | Document detail, versions, expiry, extraction/review status | Student |
| `POST /api/v1/documents/{id}/versions` | Replace/add a version (multipart `file`, optional `expires_on`) → `202` | Student, upload limit |
| `PATCH /api/v1/documents/{id}` | Update metadata (category, label) — no content change | Student |
| `DELETE /api/v1/documents/{id}` | Soft-delete document; triggers re-evaluation | Student |
| `GET /api/v1/documents/{id}/download-url` | Short-lived signed URL for own document (current version or `version_id`) | Student |

### 2.5 Scholarships and verification (`scholarships`)

| Method & path | Purpose | Auth |
|---|---|---|
| `GET /api/v1/scholarships` | Search verified/needs-verification Master's cycles (filters, sort, cursor) | Student, **60/min (PDF)** |
| `GET /api/v1/scholarships/{id}` | Scholarship detail: cycles, funding, requirements, fields, sources, claims/evidence, last verified | Student |
| `POST /api/v1/scholarships/{id}/assess` | Run eligibility + match for the caller on a cycle (optional `cycle_id`) | Student |
| `POST /api/v1/admin/cycles/{id}/verify` | Trigger re-verification of a cycle | Admin, `202` |
| `GET /api/v1/admin/review-queue?status=&cursor=` | Verification conflicts / low-confidence items (no document contents) | Admin |
| `POST /api/v1/admin/review-queue/{id}/resolve` | Accept/reject a claim or resolve conflict with reason | Admin |

### 2.6 Eligibility and matching (`assessment`)

| Method & path | Purpose | Auth |
|---|---|---|
| `GET /api/v1/matches?min_score=&field_id=&funding_status=&sort=-score&cursor=` | Ranked matches with score, reasons, eligibility summary, gaps | Student |
| `GET /api/v1/matches/{id}` | Match detail with per-criterion assessment and missing items | Student |
| `GET /api/v1/assessments/{id}` | Eligibility assessment detail (`pass/fail/unknown` per criterion) | Student |

### 2.7 Applications (`applications`)

| Method & path | Purpose | Auth |
|---|---|---|
| `GET /api/v1/applications?status=&cursor=&limit=` | List own applications with current status and cycle summary | Student |
| `POST /api/v1/applications` | Start/track an application for a cycle (`{cycle_id}`; idempotent per user+cycle) | Student |
| `GET /api/v1/applications/{id}` | Application, current version, versions history, approval status, submission record | Student |
| `POST /api/v1/applications/{id}/prepare` | Queue AI drafting workflow for a version (`202`) | Student |
| `POST /api/v1/applications/{id}/versions` | Create next immutable version with answers, declarations, documents, destination | Student |
| `GET /api/v1/applications/{id}/versions/{version_id}` | Immutable version snapshot (fields, documents, hash, destination) | Student |
| `GET /api/v1/applications/{id}/versions/{version_id}/readback` | Latest extension readback vs approved values (review evidence) | Student |
| `PATCH /api/v1/applications/{id}/status` | Student-recorded status update: `under_review`, `accepted`, `rejected` | Student |

### 2.8 Approvals (`applications`)

| Method & path | Purpose | Auth |
|---|---|---|
| `POST /api/v1/applications/{id}/approvals` | **Approve & Apply** for one version hash → approval + expiry (`201`) | Student + fresh sign-in, **10/hour (PDF)** |
| `GET /api/v1/applications/{id}/approvals` | Approval history for the application (live, consumed, voided, expired) | Student |

### 2.9 Browser connections and commands (`browser`)

| Method & path | Purpose | Auth |
|---|---|---|
| `POST /api/v1/browser/pairing-codes` | Create one-time pairing code (5-minute expiry) | Student |
| `POST /api/v1/browser/pair` | Exchange code + device info for a scoped, revocable token (shown once) | Public (rate-limited) |
| `GET /api/v1/browser/connections` | List own paired devices, last seen, policy state | Student |
| `DELETE /api/v1/browser/connections/{id}` | Revoke a connection immediately | Student |
| `GET /api/v1/browser/commands` | Poll pending typed commands for this connection (`inspect, fill, select, attach, next, readback, submit`) | Extension |
| `POST /api/v1/browser/commands/{id}/result` | Report command state + form readback → next state | Extension, **120/min (PDF)** |

### 2.10 Notifications (`notifications`)

| Method & path | Purpose | Auth |
|---|---|---|
| `GET /api/v1/notifications?unread=&kind=&cursor=&limit=` | List dashboard notifications (newest first) | Student |
| `PATCH /api/v1/notifications/{id}` | Mark read/unread (`{read: true|false}`) | Student |
| `GET /api/v1/notifications/unread-count` | Unread badge count (proposed) | Student |

### 2.11 AI workflows (`ai`)

| Method & path | Purpose | Auth |
|---|---|---|
| `POST /api/v1/workflows/discovery` | Start scholarship discovery for the caller's preferred fields (`202`, workflow id) | Student, budget-checked |
| `GET /api/v1/workflows?status=&cursor=` | List own workflows for AI Agent Activity | Student |
| `GET /api/v1/workflows/{id}` | Workflow status, agent tasks, budgets/tokens/cost, human-review stops (no raw prompts/secrets) | Student |
| `POST /api/v1/workflows/{id}/cancel` | Cancel queued/running workflow (not after submit grant) | Student |

### 2.12 Administration (`admin`)

| Method & path | Purpose | Auth |
|---|---|---|
| `GET /api/v1/admin/jobs?status=&queue=&cursor=` | Job/task overview incl. failed-job list | Admin |
| `POST /api/v1/admin/jobs/{id}/retry` | Re-queue an eligible failed system job (never `submit`) | Admin |
| `GET /api/v1/admin/portal-policies` | List per-portal automation policies (proposed) | Admin |
| `PUT /api/v1/admin/portal-policies` | Set policy for an HTTPS origin: `allowed`, `manual_only`, `unknown` (proposed) | Admin |
| `POST /api/v1/admin/users` | Create admin/student accounts (proposed; v1 single user) | Admin |

> The PDF lists `GET /admin/review-queue`, `GET /admin/jobs`, and `POST /admin/cycles/{id}/verify`; the others are proposed for operations completeness.

## 3. Representative endpoint specifications

### 3.1 `POST /api/v1/auth/register` — Proposed detail for PDF endpoint

- **Purpose:** create a student account in `pending_verification` state and send a verification email.
- **Auth:** public; rate-limited (proposed 5/hour per IP).
- **Request:**

```json
{ "email": "student@example.com", "password": "correct horse battery staple", "full_name": "A. Student" }
```

- **Validation:** email format + length ≤ 254, normalized lower-case for uniqueness; password ≥ 12 chars and rejected if breached/common (Argon2id at rest); `full_name` optional at registration (can be completed in profile).
- **Response `201`:**

```json
{
  "user": { "id": "5c2f1a90-6a14-4f0e-9d7e-2f7f0e9a1b2c", "email": "student@example.com", "status": "pending_verification" },
  "message": "Verification email sent."
}
```

- **Errors:** `422 validation_error` (bad email / weak password), `409 email_taken` (generic message; also returned for existing unverified email after re-sending verification), `429`.
- **Notes:** login is refused until email is verified (resend via `POST /auth/email-verifications`). Registration does not require any profile fields or documents.

### 3.2 `POST /api/v1/auth/login` — PDF representative endpoint

| Field | Value |
|---|---|
| **Purpose** | Sign in and start a server-side session |
| **Request → response** | `email`, `password` → `user`, cookie (PDF) |
| **Auth and validation** | Public; email format, password non-empty; Argon2id verification; constant-time failure; optional TOTP challenge (`422 totp_required` with challenge id or separate verify step) |
| **Errors and limit** | `401 invalid_credentials`, `403 account_disabled / email_not_verified`, `429`; **5 per minute (PDF)** |

```json
// Request
{ "email": "student@example.com", "password": "correct horse battery staple" }

// Response 200
{
  "user": { "id": "5c2f1a90-6a14-4f0e-9d7e-2f7f0e9a1b2c", "email": "student@example.com", "roles": ["student"], "email_verified": true },
  "csrf_token": "base64url-random-token"
}
```

```http
Set-Cookie: scholar_session=<opaque-token>; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=...
```

- Session token is stored hashed in `user_sessions` with `expires_at`; each login rotates/creates a session; logout/revocation sets `revoked_at` (immediate revocation).
- Failed logins and lockout/throttle events are audited without passwords.

### 3.3 `PUT /api/v1/me/preferred-fields` — Proposed

- **Purpose:** atomically replace the student's preferred fields and custom entries (add/remove/update in one call).
- **Auth:** student; CSRF; own data only.
- **Request:**

```json
{
  "fields": [
    { "field_id": "a9e1c7d2-7b2a-4f18-9f30-5a6b7c8d9e0f" },
    { "field_id": "b3d4e5f6-1a2b-4c3d-8e9f-0a1b2c3d4e5f" }
  ],
  "custom_fields": [ "Climate adaptation policy" ]
}
```

- **Validation:** `fields` ≤ 50; unique `field_id`s; each exists and is a selectable taxonomy node (leaf preference; selecting a parent selects only that node unless the UI expanded children — server validates existence, not UI semantics); `custom_fields` ≤ 10, trimmed, 2–100 chars, no duplicates; total non-empty.
- **Response `200`:** `{ "items": [ { "id": "...", "field": { "id": "...", "path": ["Engineering", "Computer Engineering", "Robotics"] }, "custom_text": null } ] }` (or full list with `field_id`/`custom_text`).
- **Errors:** `422 validation_error` (unknown/inactive field, duplicates, too many), `404` if another user's data is addressed (not possible here), `429`.
- **Side effects:** emits `preferred_fields.updated` in the same transaction (outbox); matching is refreshed; no AI suggestion is auto-added.

### 3.4 `POST /api/v1/documents` — PDF representative endpoint

| Field | Value |
|---|---|
| **Purpose** | Upload a document file under a category |
| **Request → response** | `multipart/form-data`: `file`, `category` (optional `label`, `expires_on`) → `202` `id`, `scan_state` (PDF) |
| **Auth and validation** | Student; allow-listed types (proposed: PDF, PNG, JPEG), max size (proposed 20 MB), non-empty, MIME check against magic bytes, malware scan queued, filename sanitized, **20 per hour (PDF)** |
| **Errors and limit** | `413 file_too_large`, `415 unsupported_media_type`, `422 validation_error`, `429`; **20 per hour (PDF)** |

```json
// 202 Accepted
{
  "id": "d4f1c2b3-5e6f-4a70-8b91-2c3d4e5f6a7b",
  "category": "transcript",
  "scan_state": "pending",
  "version": { "id": "e5a6b7c8-9d0e-4f1a-8b2c-3d4e5f6a7b8c", "number": 1, "size": 482113, "mime": "application/pdf" },
  "application_recheck_queued": true
}
```

- **Validation details:** category must be one of the 16 categories; `expires_on` optional ISO date; the storage key is server-generated; the original filename is stored only as sanitized metadata.
- **Processing:** malware scan → OCR/text extraction (only after LLM-processing consent if sent to an LLM provider; deterministic text extraction always allowed) → `document.version_added` event → re-assessment; uploads are **optional** and never gate profile use.
- **Errors:** `401`, `403` (CSRF), `409` duplicate idempotency conflict, `413`, `415`, `422`, `429`; infected files → accepted then marked `scan_state: "infected"` and unusable (notification/audit), or rejected at scan completion.

### 3.5 `GET /api/v1/scholarships` — PDF representative endpoint

| Field | Value |
|---|---|
| **Purpose** | Search verified/needs-verification Master's cycles worldwide |
| **Request → response** | `country`, `field`, `funding`, `deadline` filters (+ `q`, cursor/sort) → page `{items, next_cursor}` (PDF) |
| **Auth and validation** | Student; allow-listed filters only; defaults enforce `degree_level = masters` and primary-result funding scope; when `funding_status` is omitted, results include only `verified_fully_funded` and `funding_needs_verification` (marked unverified) — non-fully-funded/expired/unavailable are excluded; `422` invalid filter |
| **Errors and limit** | `422 validation_error`; `429`; **60 per minute (PDF)** |

Query example:

```http
GET /api/v1/scholarships?q=artificial+intelligence&country=DE&field_id=a9e1c7d2-7b2a-4f18-9f30-5a6b7c8d9e0f&funding=verified_fully_funded&deadline_before=2027-03-31&sort=deadline_at&limit=20
```

```json
{
  "items": [
    {
      "id": "7b1f2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
      "name": "Example Global Excellence Scholarship",
      "organisation": "Example University",
      "country": "DE",
      "degree_level": "masters",
      "cycle": {
        "id": "3c4d5e6f-7a8b-4c9d-9e0f-1a2b3c4d5e6f",
        "intake": "2027-28",
        "deadline_at": "2027-01-15T23:59:00Z",
        "timezone": "Europe/Berlin",
        "funding_status": "verified_fully_funded",
        "verified_at": "2026-12-20T10:15:00Z"
      },
      "fields": [ { "id": "a9e1c7d2-7b2a-4f18-9f30-5a6b7c8d9e0f", "name": "Artificial Intelligence" } ],
      "funding_summary": "Full tuition + monthly living stipend",
      "official_url": "https://www.example.edu/scholarships/global-excellence",
      "verification_source": "https://www.example.edu/scholarships/global-excellence",
      "last_verified_at": "2026-12-20T10:15:00Z"
    }
  ],
  "next_cursor": "eyJpZCI6IjNjNGQ1ZTZmLTdhOGItNGM5ZC05ZTBmLTFhMmIzYzRkNWU2ZiJ9"
}
```

- `GET /scholarships/{id}` returns cycles, funding rows, requirements, fields, sources, and claims with quotes/verification dates. A `funding_needs_verification` item is clearly labelled and never carries a "Verified" badge.
- Deadline filters are interpreted as UTC instants; the UI renders each deadline in its stored time zone and displays the early-end warning when the source omitted a time zone.

### 3.6 `POST /api/v1/scholarships/{id}/assess` — Proposed

- **Purpose:** compute eligibility + match for the caller on one cycle for scholarship `{id}`.
- **Auth:** student; eligibility runs synchronously (deterministic); owner only.
- **Request:** `{ "cycle_id": "3c4d5e6f-..." }` (optional; defaults to the latest active non-expired cycle).
- **Validation:** scholarship exists and is `masters`; cycle exists and has verified facts (`verified_at` present); profile exists.
- **Response `200`:**

```json
{
  "assessment": {
    "id": "9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d",
    "cycle_id": "3c4d5e6f-7a8b-4c9d-9e0f-1a2b3c4d5e6f",
    "result": "unknown",
    "criteria": [
      { "requirement_id": "r1...", "kind": "language", "outcome": "unknown", "reason": "IELTS score not provided", "need": "required", "state": "missing" },
      { "requirement_id": "r2...", "kind": "eligibility", "outcome": "pass", "reason": "Bachelor's degree in a relevant field" }
    ],
    "input_hash": "4f9c...e1",
    "created_at": "2026-12-25T12:00:00Z"
  },
  "match": { "id": "0b1c2d3e-...", "score": 72, "reasons": ["Field match: Artificial Intelligence", "Eligibility unknown: language requirement missing"] }
}
```

- **Errors:** `404 scholarship_not_found`, `409 cycle_not_verified`, `422 validation_error`, `429`.
- **Notes:** re-assessments after profile/document changes are queued automatically; results are cached by `input_hash`.

### 3.7 `POST /api/v1/applications/{id}/versions` — Proposed

- **Purpose:** persist the next **immutable** application version (answers, declarations, documents, destination) and compute its SHA-256 hash.
- **Auth:** student (owner); CSRF; `Idempotency-Key` supported.
- **Request:**

```json
{
  "answers": [
    { "key": "motivation_statement", "label": "Motivation statement", "value": "…", "origin": "student_edited" },
    { "key": "research_proposal_summary", "label": "Research proposal summary", "value": "…", "origin": "ai_draft" }
  ],
  "declarations": [
    { "key": "declaration_truthful", "label": "I confirm the information is truthful", "ticked": true }
  ],
  "documents": [
    { "document_version_id": "e5a6b7c8-9d0e-4f1a-8b2c-3d4e5f6a7b8c", "requirement_id": "r3..." }
  ],
  "destination": {
    "origin": "https://portal.example.edu",
    "apply_url": "https://portal.example.edu/apply/123",
    "portal_name": "Example University Portal"
  }
}
```

- **Validation:** answers unique keys, value length limits; `origin` only settable to `student_edited` by the student (AI drafts arrive with `ai_draft`); declarations are only accepted as truthy from the student request (never generated by an agent); every referenced `document_version_id` belongs to the caller, is the current version of a non-deleted document, and has `scan_state = clean`; destination origin is HTTPS and must match the origin of the cycle's official apply URL (or an admin-approved portal origin); all required fields/documents for the cycle are present and valid (language expiry, grade availability, etc.) — otherwise `422 missing_requirements` with gap details.
- **Response `201`:**

```json
{
  "id": "1f2e3d4c-5b6a-4c7d-8e9f-0a1b2c3d4e5f",
  "application_id": "6f1c0d2e-6a0d-4a0b-9d0a-1f2e3b4c5d6e",
  "number": 3,
  "hash": "9f2c1d7e5b4a3c6d8e0f1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d",
  "destination": { "origin": "https://portal.example.edu", "apply_url": "https://portal.example.edu/apply/123", "portal_name": "Example University Portal", "policy": "manual_only" },
  "application_status": "ready_for_review",
  "created_at": "2026-12-25T12:30:00Z"
}
```

- **Errors:** `404` (not owner/not found), `409 stale_version` (optional `If-Match` on application status), `422 validation_error / missing_requirements`, `429`.
- **Side effects:** previous live approvals for this application are voided (new version supersedes); application moves to `ready_for_review`; notification `ready_for_approval`.

### 3.8 `POST /api/v1/applications/{id}/approvals` — PDF representative endpoint

| Field | Value |
|---|---|
| **Purpose** | Approve & Apply for one exact version hash |
| **Request → response** | `version_id`, `hash`, `confirmed` → `approval`, `expiry` (PDF) |
| **Auth and validation** | Owner, **fresh sign-in**; version must be the current complete version; hash must equal server-computed version hash; `confirmed` must be `true`; all legal declarations ticked by the student in this version; no live approval exists; **10 per hour (PDF)** |
| **Errors and limit** | `403 reauthentication_required`, `404`, `409 stale_version / approval_already_live`, `422 hash_mismatch / version_incomplete / validation_error`, `429`; **10 per hour (PDF)** |

```json
// Request
{ "version_id": "1f2e3d4c-5b6a-4c7d-8e9f-0a1b2c3d4e5f", "hash": "9f2c1d7e5b4a3c6d8e0f1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d", "confirmed": true }

// 201 Created
{
  "id": "7a8b9c0d-1e2f-4a3b-8c4d-5e6f7a8b9c0d",
  "version_id": "1f2e3d4c-5b6a-4c7d-8e9f-0a1b2c3d4e5f",
  "hash": "9f2c1d7e5b4a3c6d8e0f1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d",
  "expires_at": "2026-12-26T12:30:00Z",
  "created_at": "2026-12-25T12:30:00Z"
}
```

- **Behavior:** inserts one live approval row (partial unique index prevents duplicates), moves the application to `awaiting_approval`, writes `application.approval_created` audit, and notifies the Browser Agent path. **Agents cannot call this endpoint** (session + fresh sign-in + CSRF required; agent/service credentials are not accepted on student endpoints).
- **Voiding:** any material change (new version, profile change, document replacement/expiry, scholarship rule revision, readback mismatch) voids the approval; the student must create/review/approve a new version.
- **Expiry:** 24 hours after creation; expired approvals are unusable and shown as expired.

### 3.9 `POST /api/v1/browser/commands/{id}/result` — PDF representative endpoint

| Field | Value |
|---|---|
| **Purpose** | Extension reports command execution state and form readback; returns next state |
| **Request → response** | `state`, `readback` → `next state` (PDF) |
| **Auth and validation** | Paired device (scoped bearer token); command belongs to this connection's owner; command is next in `seq` order, not expired, not already reported; readback schema validated; **120 per minute (PDF)** |
| **Errors and limit** | `401 invalid_or_revoked_token`, `403 origin_not_allowed`, `404`, `409 duplicate_or_out_of_order`, `422 validation_error`, `429`; **120 per minute (PDF)** |

```json
// Request
{
  "state": "completed",
  "readback": {
    "url": "https://portal.example.edu/apply/123",
    "fields": [
      { "key": "full_name", "value": "A. Student" },
      { "key": "motivation_statement", "value": "…" }
    ],
    "files": [ { "requirement_id": "r3...", "filename": "transcript.pdf", "attached": true } ]
  },
  "error": null
}

// 200 OK
{ "next_state": "awaiting_student", "command_state": "completed", "approval_voided": false }
```

- `state` ∈ `completed`, `failed`; `readback` required for `inspect`/`readback` commands; `error` object (`code`, `message`, `field_key?`) for failures (never includes page secrets).
- **Readback handling:** for `readback` commands the server compares returned values with the approved version's canonical values; any difference voids the live approval, records audit `application.approval_voided`, and returns `next_state: "awaiting_student"` with `approval_voided: true`. A matching readback with a live, unexpired, unconsumed approval allows the server to enqueue a `submit` command (the submit grant). Other `next_state` values: `continue`, `awaiting_student`, `submitted`, `submission_unconfirmed`.
- **Submit reporting:** `submit` command result may be `completed` with a recognised confirmation (receipt evidence) → `submission_records.state = confirmed`, application `submitted`; ambiguous/timeout/interrupted → `submission_unconfirmed`. The server never re-issues `submit` automatically.

**Browser pairing and polling (summary)**

| Endpoint | Request | Response | Notes |
|---|---|---|---|
| `POST /api/v1/browser/pairing-codes` | empty | `201 {code, expires_at}` (5 min) | Student session + CSRF; code single-use. |
| `POST /api/v1/browser/pair` | `{code, device: {name, browser}}` | `200 {connection_id, token, token_expires_at?}` | Public rate-limited; token shown once; scoped to `/browser/*`; stored hashed. Errors: 401/409 (`code_invalid_or_expired`), 422, 429. |
| `GET /api/v1/browser/commands` | optional `limit` | `200 {items: [{id, seq, application_id, kind, payload, expires_at}], next_cursor}` | Extension token only. Marks returned commands `delivered`; expired commands excluded/expired. |
| `DELETE /api/v1/browser/connections/{id}` | — | `204` | Owner; immediate revocation; pending commands cancelled. |

### 3.10 `POST /api/v1/workflows/discovery` and `GET /api/v1/workflows/{id}` — Proposed detail for PDF endpoints

- **Purpose:** start worldwide Master's discovery using the caller's preferred fields; inspect progress/tasks/cost.
- **Auth:** student; CSRF; `Idempotency-Key` supported; per-user budget/rate checked (proposed 10/hour).
- **Request:** `{}` (uses saved preferences) or optional `{ "field_ids": [...], "countries": ["DE","SE"] }` — optional scope narrows the search but **does not** modify saved preferences.
- **Response `202`:** `{ "workflow_id": "2b3c4d5e-...", "status": "queued" }`.
- **`GET /api/v1/workflows/{id}` `200`:**

```json
{
  "id": "2b3c4d5e-6f7a-4b8c-9d0e-1f2a3b4c5d6e",
  "kind": "discovery",
  "status": "running",
  "created_at": "2026-12-25T12:00:00Z",
  "tasks": [
    { "id": "t1...", "agent": "research", "status": "succeeded", "attempts": 1 },
    { "id": "t2...", "agent": "verification", "status": "running", "attempts": 1 }
  ],
  "usage": { "tokens": 18400, "cost": "0.42", "currency": "USD", "budget_remaining": "4.58" },
  "human_review_required": false
}
```

- **Errors:** `404` (other user's workflow), `409 workflow_not_running` (cancel), `422`, `429 budget_exceeded / rate_limited`.
- Raw prompts, provider payloads, and document text are never returned by this endpoint.

### 3.11 `GET /api/v1/notifications` and `PATCH /api/v1/notifications/{id}` — Proposed detail for PDF endpoints

- **GET:** filters `unread` (bool), `kind` (allow-listed), cursor/limit; newest first; response `{items, next_cursor}`. Item:

```json
{
  "id": "8c9d0e1f-2a3b-4c5d-9e6f-7a8b9c0d1e2f",
  "kind": "missing_document",
  "ref": { "application_id": "6f1c0d2e-...", "requirement_id": "r3...", "label": "Transcript" },
  "title": "Missing required document: Transcript",
  "body": "Example University requires an official transcript for this scholarship. Upload it in My Documents, then re-assessment runs automatically.",
  "read_at": null,
  "created_at": "2026-12-25T12:05:00Z"
}
```

- **PATCH:** `{ "read": true }` → `200` updated notification; owner only (`404` for others); CSRF required; idempotent.
- Every notification explains **what is missing and why** (kind-specific template rendered server-side from `ref`, no LLM fabrication).

## 4. Pagination, filtering, sorting, and concurrency recipes

```http
GET /api/v1/matches?funding_status=verified_fully_funded&min_score=60&sort=-score&limit=20&cursor=eyJ...
If-Match: "rev-7"
```

```json
{ "items": [ ... ], "next_cursor": "eyJzY29yZSI6NjgsImlkIjoiLi4uIn0" }
```

- Cursors are opaque, signed/encoded, and bound to the filter/sort set; changing filters with an old cursor → `422 invalid_cursor`.
- `limit > 100` → `422`; defaults to 20.
- Mutable endpoints that accept `If-Match` return `409 stale_version` when the resource changed (e.g., `PATCH /applications/{id}/status` after a new version, `PATCH /me/profile` after concurrent edit, admin policy updates).
- Idempotency replay with the same `Idempotency-Key` and different body → `422 idempotency_key_reused`.

## 5. Rate limits

| Endpoint / scope | Limit | Source |
|---|---|---|
| `POST /api/v1/auth/login` | 5 per minute (per account/IP key) | **PDF** |
| `POST /api/v1/documents` (+ version upload) | 20 per hour per student | **PDF** |
| `GET /api/v1/scholarships` | 60 per minute per student | **PDF** |
| `POST /api/v1/applications/{id}/approvals` | 10 per hour per student | **PDF** |
| `POST /api/v1/browser/commands/{id}/result` | 120 per minute per connection | **PDF** |
| `POST /api/v1/browser/pair` | 10 per minute per IP | Proposed |
| `POST /api/v1/auth/register`, `/password-resets`, `/email-verifications` | 5 per hour per IP/email | Proposed |
| `POST /api/v1/workflows/discovery` | 10 per hour per user + LLM budget | Proposed |
| Default authenticated API | 300 per minute per user; auth endpoints stricter | Proposed |
| Default extension polling (`GET /browser/commands`) | 120 per minute per connection | Proposed |

- Limits are enforced with Redis counters at the API edge and/or per dependency; responses include `Retry-After`.
- Rate-limit keys are per-user/per-connection where authenticated; never shared across users in a way that leaks data.
- Login throttling and lockout alerts feed the monitoring/alerting requirements in [07](07-security-and-privacy.md) and [08](08-deployment-architecture.md).

## 6. Error code catalogue (selected)

| HTTP | `code` examples | When |
|---|---|---|
| 401 | `not_authenticated`, `invalid_credentials`, `invalid_or_revoked_token`, `session_expired` | Missing/expired session, wrong password, revoked extension token |
| 403 | `forbidden_role`, `reauthentication_required`, `origin_not_allowed`, `automation_forbidden` | Admin-only endpoint, stale fresh-sign-in, extension origin/policy violation |
| 404 | `not_found`, `document_not_found`, `workflow_not_found` | Missing resource **or another user's resource** |
| 409 | `stale_version`, `approval_already_live`, `code_invalid_or_expired`, `duplicate_or_out_of_order`, `cycle_not_verified` | State conflict / concurrency |
| 413 | `file_too_large` | Upload exceeds size limit |
| 415 | `unsupported_media_type` | Upload type not allow-listed |
| 422 | `validation_error`, `hash_mismatch`, `version_incomplete`, `missing_requirements`, `unknown_filter` | Semantic/validation failures |
| 429 | `rate_limited`, `budget_exceeded` | Rate limit or LLM budget exhausted (`Retry-After`) |

## 7. Contract governance

- FastAPI generates OpenAPI 3.1; committed to `packages/shared-contracts/`; TS types generated for `apps/web` and `apps/chrome-extension`; browser command payload schemas are shared contracts validated on both ends.
- Contract tests run in CI: schemas, permissions, error shapes, generated types current (PDF testing table).
- Browser command schema enum is fixed to `inspect | fill | select | attach | next | readback | submit`; adding a command is a security-reviewed contract change.
- No endpoint ever returns raw documents by storage key; file access is only through short-lived signed URLs after authorization.
