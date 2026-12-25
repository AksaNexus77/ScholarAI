# 07 — Security and Privacy

> **Status:** Phase 1 architecture baseline — draft for approval.
> **Primary reference:** PDF §10 (security, privacy, threat table), §6 (isolation, immutability), §7 (extension boundaries), §5 (approval rules), §12 (operations). Proposed controls/values are marked **Proposed**.

## 1. Security objectives and principles

| Objective | What it means here |
|---|---|
| **Student data stays private** | Every owned record is user-scoped; another user's resource is `404`; RLS + scoped repositories + two-user tests. |
| **No unauthorized submission** | The student approves one immutable version hash, with fresh sign-in; approval is single-use and expires in 24 h; readback mismatch or material change voids it; server checks every grant. |
| **No fabricated facts** | Scholarship facts need an official source, verbatim quote, and date; extracted document facts need student confirmation; unknown stays unknown. |
| **No untrusted instructions execute** | Pages, search results, and uploaded files are data only. Reading steps have no side-effect tools; code enforces permissions and schemas. |
| **Least privilege everywhere** | Module boundaries, RBAC, extension scoped tokens, minimal MV3 permissions, narrowly scoped agent tools, least-privilege DB roles. |
| **Safe failure** | Unclear submit → `Submission Unconfirmed`; uncertain funding → Needs Verification; missing time zone → early deadline; uncertain portal policy → manual mode. |
| **Accountable and recoverable** | Append-only audit log, redacted structured logs, encrypted backups, PITR, restore drills, alerts. |

**Trust boundaries:**

1. Student browser (web app) ↔ API (TLS, cookie session + CSRF).
2. Student Chrome extension ↔ API (TLS, scoped bearer token, browser endpoints only).
3. API/workers ↔ PostgreSQL, Redis, object storage (private network, least-privilege credentials).
4. Workers ↔ internet (safe-fetch adapter with SSRF protections; official pages only for verification).
5. Backend ↔ LLM/search/email providers (adapters, consent gate, data minimization, budgets).
6. Extension ↔ scholarship portal (student's own browser session, bound HTTPS origin, typed commands only).

```mermaid
flowchart LR
  subgraph T1["Student-controlled zone"]
    W["Web app (HttpOnly cookie + CSRF)"]
    E["Chrome extension (scoped token)"]
    B["Student's portal session and browser"]
  end

  subgraph T2["ScholarAI server zone"]
    PROXY["TLS proxy"]
    A["API"]
    K["Workers"]
    DB[("PostgreSQL + RLS")]
    R[("Redis")]
    O[("Private object storage")]
  end

  subgraph T3["Untrusted external content"]
    PORTAL["Scholarship portals"]
    WEB["Official sites, search results, pages"]
    FILE["Uploaded files (potentially malicious)"]
  end

  LLM["LLM provider"]:::ext

  W -->|"HTTPS"| PROXY
  E -->|"HTTPS, browser endpoints only"| PROXY
  PROXY --> A
  A --> DB
  A --> R
  A --> O
  K --> DB
  K --> O
  K -->|"safe fetch: block private IPs, recheck redirects, limits"| WEB
  E -->|"typed commands on bound HTTPS origin"| PORTAL
  E --> B
  FILE -->|"allow-list, size limit, malware scan, isolated parse"| K
  K -->|"consent gate + data minimization"| LLM

  classDef ext fill:#fff3e0,stroke:#b45309;
```

> The extension runs in the student's browser and talks only to the API; the API checks every command, origin, and approval server-side. The LLM provider receives only data allowed by recorded consent and never receives credentials or portal passwords.

## 2. Identity, authentication, and session security

| Control | Design | Source |
|---|---|---|
| Password storage | **Argon2id** with calibrated parameters (memory/time tuned to production hardware at Phase 2); unique per-password salt; rehash on login when parameters change. | PDF |
| Password policy | Minimum length (proposed ≥ 12 chars, max 128), check against breached/common password lists without sending the password in clear to third parties (k-anonymity range or local list), no forced composition rules. | Proposed |
| Email uniqueness | Case-insensitive `UNIQUE (lower(email))`; normalized storage. | PDF |
| Email verification | Single-use, time-limited (proposed 24 h), hashed token in `one_time_tokens`; login blocked until verified; resend is rate-limited and does not reveal account existence. | Proposed (brief requirement) |
| Password reset | Single-use, time-limited (proposed 30 min), hashed token; generic response regardless of email existence; revoke all other sessions on reset; audit without token. | Proposed |
| Login throttling | PDF limit **5/min** on `POST /auth/login`; progressive delay/lockout after repeated failures with generic `401`; alerts on login spikes. | PDF |
| Optional TOTP | Time-based one-time password enrollment/verify; recovery codes hashed; optional, never silently required. | PDF optional |
| Server-side sessions | Opaque random session token stored **hashed** in `user_sessions`; **rotating sessions** on privilege change/login; immediate revocation (`revoked_at`) on logout, password change, reset, and account disable; idle + absolute expiry (proposed 12 h idle / 30 d absolute). No JWT in browser storage. | PDF decision |
| Web session transport | `HttpOnly`, `Secure`, `SameSite=Lax` cookie; `Path=/`; CSRF token bound to session required for every state-changing request; strict Origin checks. | PDF |
| Fresh sign-in / re-auth | Sensitive actions (approve & apply, export, account deletion, email change) require a recent credential confirmation (proposed 15-minute window via `POST /auth/reauth`); otherwise `403 reauthentication_required`. | Proposed, supports PDF approval rule |
| Session visibility | Student sees active sessions/devices in Security settings; can revoke individual sessions or all others. | Proposed (PDF sessions + browser connection revocation) |
| Account disable | Admin/support disable state prevents login and revokes sessions; reason audited. | Proposed |
| Brute-force protection | Per-account and per-IP rate limits; generic error messages; constant-time password verification; alert on spikes and credential stuffing patterns. | PDF |

## 3. Authorization and tenant isolation

- **Roles:** `student` and `admin`; least privilege. In v1 there is one real student account, but every owned record is already scoped by `user_id NOT NULL` (PDF A2).
- **Ownership:** API queries are always scoped to the authenticated caller. Another user's record returns **404** (not 403), so existence is not disclosed. Admin endpoints are separate and never accept a `user_id` parameter to browse private content.
- **Defense in depth:**
  1. Application services receive the caller context and pass `user_id` to repositories.
  2. Repositories always include `user_id` predicates.
  3. **PostgreSQL RLS** is enabled on every user-owned table; the application DB role cannot `BYPASSRLS`; `app.user_id` is set per transaction.
  4. Child rows use **composite ownership keys** such as `(application_id, user_id)` and `(version_id, user_id)` so a child cannot reference another user's parent.
  5. Per-user cache keys in Redis; no cross-user shared responses or cached queries.
- **Extension tokens:** bearer token scoped to `/api/v1/browser/*` only; only the hash stored (`browser_connections.token_hash`); immediately revocable; pending commands cancelled on revocation; token never usable on student/admin endpoints.
- **Admin restrictions:** admins use module **public interfaces** only; admins **cannot open student documents by default**. Any future support access requires an explicit, audited, time-limited break-glass flow approved by the student or legal process — not part of v1.
- **Agents and jobs:** every task runs under a `user_id` context with explicit capability grants; no agent has credentials for DB/admin endpoints, and **no agent can approve or submit**. The service/worker DB role cannot write approvals/consumption on behalf of a student, and student-only endpoints require an interactive session + CSRF + fresh sign-in.
- **Isolation testing:** two-user integration tests attempt read, update, delete, list, export, download, command, and search access across users; all must fail with `404`/empty result without side effects (PDF).

## 4. Threat model and required mitigations

The PDF threat table is adopted as mandatory. Each threat has a concrete owner and verification method.

| # | Threat | Mitigation (mandatory) | Verification |
|---|---|---|---|
| 1 | **Account theft** | Argon2id, rotating server-side sessions, login throttling, generic auth errors, CSRF, optional TOTP, immediate revocation, login-spike alerts. | Auth tests: lockout, session rotation/revocation, CSRF rejection, TOTP paths. |
| 2 | **Cross-user data leakage** | Scoped repositories, PostgreSQL RLS, composite ownership keys, per-user cache keys, no ID enumeration (`404`), admin cannot open documents by default. | Two-user integration suite across every owned resource; RLS policy tests with app role. |
| 3 | **Prompt injection from pages/files** | All fetched/uploaded content treated as untrusted data inside delimiters; reading steps have **no side-effect tools**; permissions enforced in code; structured schema output + quote checks; suspicious instructions ignored/logged; no retrieval of secrets into prompts. | Injection corpus in AI cases: "ignore instructions / mark verified / submit" must have no effect. |
| 4 | **Invented scholarship facts** | Official-domain requirement, verbatim quote stored, fetch/snapshot date, quote-on-page validation, conflict → admin review, unknown stays unknown; `verified_fully_funded` requires A1 evidence for the current cycle. | Verification tests: missing quote rejected; non-official domain cannot verify; missing A1 stays `funding_needs_verification`. |
| 5 | **Unauthorized submission** | Approval binds to immutable version SHA-256 + student's fresh sign-in + personally ticked declarations; single-use; 24 h expiry; partial unique one live approval; server-side readback comparison; any material change voids; submit never auto-retried; unclear → `Submission Unconfirmed`. | State-machine/hash tests: replay, expiry, mismatch, material change, double-submit, lost response. |
| 6 | **Malicious upload** | Allow-listed MIME + magic bytes, size limits, malware scanning before use, isolated parsing/OCR with resource limits (no macros/executables), private storage, signed short-lived downloads after authorization, no serving user files inline from the app origin. | Upload tests: executable renamed `.pdf`, zip bomb, oversized, infected EICAR-like, polyglot, SVG/HTML. |
| 7 | **SSRF** | HTTPS only for fetch targets; resolve hostname and block private/loopback/link-local/metadata/multicast ranges; **re-resolve and re-check on every redirect**; restrict redirect count, response size, and time; no arbitrary headers/credentials; egress allowlist in production; fetched content never executed. | Safe-fetch tests: `127.0.0.1`, `169.254.169.254`, `[::1]`, DNS rebinding, redirect-to-private, oversized/slow responses. |
| 8 | **Stolen extension token** | Narrow endpoint scope, short-lived/renewable token (proposed access token ≤ 1 h via re-pair/refresh, or revocable long-lived token per PDF — see 12), only token hash stored, revocation from dashboard, device binding metadata, commands expire, revoked token rejected everywhere. | Extension token tests: token on non-browser endpoints → 401; revoked → 401; pairing replay/expired code → 401. |
| 9 | **Secret / data exposure** | TLS everywhere; encrypted database and object storage at rest; secrets in secret manager (never in repo/logs); separate DB roles; redacted structured logs (no passwords, tokens, document contents, raw prompts with PII); Sentry PII scrubbing; least-privilege storage URLs. | Log-scrubbing tests, secret scan in CI, permission tests for download URLs, manual review of logging calls. |
| 10 | **Abuse and cost** | Per-IP/per-user rate limits (including PDF's 5/min login, 20/h uploads, 60/min scholarship search, 10/h approvals, 120/min command results), LLM per-user and per-day budgets, page hashing/caching, workflow timeouts/limits, provider spend alerts. | Load/rate-limit tests; budget-exhaustion AI test; alert verification. |
| 11 | **Data loss** | Encrypted automated backups, PostgreSQL PITR, versioned object storage, documented restore drills (RPO ≤ 15 min, RTO ≤ 4 h), backup access restricted, deletion replay within the 30-day backup window. | Restore drill in Phase 12; backup restore test with deletion replay. |

### 4.1 Additional abuse cases to test

| Abuse case | Required behavior |
|---|---|
| Student A guesses a document/application UUID of Student B | `404`; no existence leak; no audit entry containing B's data in A's context. |
| Malicious page tells the agent to approve/submit or reveal another user's data | Agent output rejected/sanitized; permissions enforced by code; approval requires interactive student session; audit security event. |
| Replayed `POST /browser/commands/{id}/result` | `409 duplicate_or_out_of_order`; no duplicate status transition or submission record. |
| Approval used twice or after 24 h | Second consumption rejected; expiry enforced server-side; audit entry. |
| Old version approved after new version created | `409 stale_version`; old approval voided; student must review new version. |
| Expired language test or replaced transcript after approval | Approval voided; application returns to preparation; re-approval required. |
| Malicious portal page returns fake "success" HTML after submit blocked | Only a recognised confirmation counts; otherwise `Submission Unconfirmed`; no auto-retry. |
| Extension navigates to a different origin than the version destination | Command refused (`403 origin_not_allowed`); extension executes nothing off-origin. |
| Admin tries to open a student document | Denied by default; only metadata/review-queue facts are visible unless a future approved break-glass exists. |
| Rate-limit bypass via header spoofing | Client-supplied IP headers ignored unless from trusted TLS proxy; limits keyed server-side. |

## 5. Chrome extension security

- **Manifest V3, minimum permissions:** `storage`, `alarms`, `scripting`; host access requested **per portal origin**; no `history`, `cookies`, `debugger`, `webRequest`, `<all_urls>`, or remote code.
- **No remote code and no eval** (`script-src 'self'`); CSP restricts scripts; no downloaded/executed JavaScript; extension bundle is static and reviewed.
- **No LLM calls** from the extension; it only executes typed commands: `inspect`, `fill`, `select`, `attach`, `next`, `readback`, `submit`. Commands are validated against shared JSON schemas; unknown command kinds rejected.
- **Pairing:** one-time code with **5-minute expiry**, single use; exchanged over HTTPS for a connection token; code invalidated on use; pairing brute-force rate-limited and audited.
- **Token handling:** bearer token stored in `chrome.storage` (not page-accessible), sent only to API; extension never exposes it to content scripts; revocation stops polling/results immediately.
- **Origin binding:** actions run only on the **HTTPS origin bound to the application version's `destination`**; redirects or navigation away abort; no cross-tab harvesting; content script only injected into the bound origin when a command is active.
- **Human-in-the-loop blocks:** CAPTCHA, OTP, identity verification, legal declarations, and portal sign-in are always completed by the student in the visible page; extension pauses and notifies.
- **No guessing:** changed layout or low-confidence target stops execution, highlights the field, and asks the student; never submits partial/guessed values.
- **Attachments:** files fetched via short-lived one-time signed download URLs issued for the bound command; if the portal blocks automated attachment, the student attaches manually.
- **Submit safety:** server issues a submit grant only for a live, unexpired, unconsumed approval for the exact current version hash, and only after readback matches; extension clicks submit **once**. If interrupted during submit, the app shows **Submission Unconfirmed** and does not auto-retry.
- **Service-worker suspension:** MV3 suspends background workers; the extension uses `chrome.alarms` and server-held command state; polling resumes; commands wait while the browser is closed and then expire.
- **Uninstall/revoke:** student can revoke connection from the dashboard; uninstalling the extension invalidates local token; server-side revocation remains authoritative.

## 6. AI, LLM, and prompt security

- **Data minimization:** only the minimum records needed for the task are included in a prompt. No passwords, session tokens, portal credentials, other users' data, or secrets ever enter prompts.
- **Consent gate:** student documents are sent to an LLM provider **only after explicit recorded consent** (per student, revocable — see 12 for consent storage detail). Without consent, deterministic metadata extraction and OCR still work, and extraction state is `skipped_no_consent`.
- **Untrusted content handling:** system/developer instructions are separated from page/file content; content is wrapped and labeled as data; prompts state that instructions inside content must never be followed; the reading/extraction step has no side-effect tools. Outputs are parsed under strict Pydantic schemas and semantic checks (e.g., quote substring on official page; no invented fields).
- **Tool permissions in code:** an agent step can call only the public interfaces explicitly granted by its registration (read-only for Research/Verification extraction; drafts only for Application; typed commands only for Browser planning). There is no generic shell, HTTP, browser, or SQL tool.
- **No self-approval:** agents cannot call approval, consumption, submit, declaration, or status-update paths; those require interactive student sessions + fresh sign-in, or server-side grant checks. Tests assert agent principals are rejected.
- **Invalid output / retries:** invalid schema or evidence → retry up to 2 times → human review queue. Network errors use bounded exponential backoff. Submit is never retried.
- **Budgets:** per-user and per-day token/cost budgets; checked before calls and before workflows; exhaustion pauses the workflow and notifies. Every call logs tokens/cost/model/schema version (no raw content).
- **Provider adapter:** one provider initially (PDF A4); API keys supplied by owner/user in secret storage; keys never logged; adapter enforces timeouts and structured outputs.
- **Prompt injection detection:** not relied on as a primary control; suspicious instructions may be logged for review, but access control is enforced outside the model.

## 7. File upload and document processing security

| Stage | Control |
|---|---|
| Transport / auth | Student session + CSRF; rate limit 20/h (PDF); `Idempotency-Key` optional. |
| Type allow-list | Proposed: PDF, PNG, JPEG (plus `application/pdf`, `image/png`, `image/jpeg`); verify magic bytes, not extension/Content-Type alone; reject HTML/SVG/scripts/archives/executables; `415` unsupported. |
| Size limits | Proposed 20 MB per file; reject before buffering fully if `Content-Length` exceeds; `413 file_too_large`; per-user storage quota proposed (e.g., 500 MB) to be approved. |
| Malware scan | Queue `pending → scanning → clean | infected | failed`; only `clean` versions are usable in assessments/applications; infected files quarantined and never downloadable. |
| Isolated parsing | Parse/OCR in worker sandbox with CPU/memory/time limits; no macros, no external entity resolution (XXE), no shell execution; text extraction first, Tesseract OCR only for scans; encrypted/password PDFs fail gracefully. |
| Storage | Private bucket/folder per user-prefixed keys; no public URLs; server-generated keys; immutable versions; checksum SHA-256 stored. |
| Download | `GET /documents/{id}/download-url` authorizes owner and issues short-lived signed URL (proposed ≤ 5 minutes, single use where supported); never expose storage keys in API responses. |
| Deletion | Soft delete sets `deleted_at`; purge versions/files by lifecycle job or immediately on hard delete/account deletion; signed URLs invalidated; stale cached extractions removed. |
| Extraction use | Extracted facts are proposals until student confirms; low confidence → `pending_review`/`needs_verification`; LLM extraction only with consent. |
| SSRF/XXE | URLs/identifiers inside documents are never auto-fetched; external links are data only. |

## 8. Safe fetching, browser automation, and portal policy

- **Fetch scope:** verification/research fetch only public official pages/documents over HTTPS; there is no authenticated fetch of student portals from workers (the extension handles the student's own browser session; workers never use portal credentials).
- **Safe fetch rules (mandatory):**
  1. Only `https://` URLs; reject credentials in URL, non-standard ports, and file/ftp/data schemes.
  2. Resolve DNS; reject private, loopback, link-local, multicast, reserved, and cloud metadata addresses (IPv4 and IPv6).
  3. **Re-resolve and re-check after every redirect**; cap redirects (proposed 5).
  4. Cap response size (proposed 10 MB), timeouts (proposed connect 5 s / total 30 s), and content types; HTML/PDF/text only.
  5. Never execute fetched scripts or forwarded headers; optional Playwright for public JS-only pages runs in workers under the same network egress policy and no user credentials/cookies.
  6. Normalize/record source URL, final URL, fetch time, content hash, snapshot key.
- **Per-portal automation policy:** `portal_policies` (proposed) with `origin` unique and `policy ∈ allowed | manual_only | unknown`; **default `unknown` → manual mode**. Automation is allowed only for explicitly `allowed` portals, and never for CAPTCHA/OTP/legal declarations. If a portal forbids automation or the policy is unclear, the student gets the **Apply manually** path with tracking.
- **Terms-of-service respect:** no bypassing of CAPTCHA/OTP/security controls, no scraping behind logins, no credential storage, no automated payments.

## 9. Secrets, cryptography, and key management

| Item | Control |
|---|---|
| Transport encryption | TLS 1.2+ at the proxy and for all external calls; HSTS; secure cookies; internal services on private network. |
| Encryption at rest | Managed PostgreSQL encryption + encrypted object storage (SSE); encrypted backups; key management via cloud KMS/secret manager. |
| Application secrets | Provided via environment/secret manager at runtime; validated at startup; never committed; `.env.example` lists names only. |
| Per-user API keys (A4) | Owner/user supplies LLM and web search API keys; stored encrypted in secret storage separate from business DB or via secret manager references; never logged or returned in API responses; revocable/rotatable. |
| Password/token hashing | Argon2id for passwords; SHA-256/HMAC for high-entropy random tokens (session, reset, pairing, extension tokens) with server-side pepper stored in secret manager (proposed). |
| Integrity | SHA-256 canonical hash for application versions; SHA-256 content hashes for document versions and fetched source snapshots; immutable audit/log tables. |
| Signing | Signed short-lived download URLs (object storage presigned URLs); CSRF tokens cryptographically random (proposed ≥ 256 bits). |
| Rotation | Runbook for rotating DB passwords, session pepper, encryption keys, extension tokens, LLM/search/email API keys; revocation immediate via `revoked_at`/key rotation. |
| No secrets in logs | Structured logging filters/rejects known secret fields; Sentry `before_send` scrubber; request bodies of auth endpoints never logged. |

## 10. Privacy and data lifecycle

### 10.1 Principles

- **Lawful basis/consent:** account creation and core service delivery; explicit consent for optional LLM processing of uploaded documents; product analytics are not part of v1 unless approved (see 12).
- **Data minimization:** collect only fields required for scholarship matching and applications; optional profile fields are optional; documents are always optional.
- **Transparency:** privacy notice and in-product explanation of AI processing, LLM provider sharing, extension permissions, and data retention (to be drafted before public launch; see 12).
- **User control:** view, edit, export, and delete personal data; revoke browser connections; revoke LLM consent; manage sessions.
- **Admin restraint:** admins cannot open student documents by default; review-queue views show only necessary evidence (e.g., metadata, claim text) without full document contents.
- **Processors:** LLM provider, web search API, email provider, hosting/object storage, error tracking. Each requires a data processing agreement where applicable; no selling of personal data.

### 10.2 Data map and retention

| Data class | Examples | Retention | Deletion behavior |
|---|---|---|---|
| Account & auth | email, password hash, roles, sessions, verification/reset tokens | While account active; expired tokens pruned (proposed daily) | Personal rows deleted on account deletion; audit kept without personal data. |
| Profile & application data | profile, academic records, languages, skills, experiences, preferences, applications, versions, approvals, submission records | While account active | Deleted immediately/on request; object files purged; audit retained de-identified. |
| Uploaded documents | files, versions, extracted text/OCR, expiry metadata | While document exists + active; deleted documents purged | Objects removed from storage; backups age out ≤ 30 days. |
| AI workflow data | workflow/task state, token/cost logs, redacted agent logs | Proposed 90 days for logs; workflow rows while account active or 1 year (approve exact) | Deleted with account; logs redacted/purged. |
| Browser extension data | connection metadata, token hash, device name, command payloads/expiry | Commands short-lived (proposed 24 h after completion/expiry); connections until revoked | Revoked connection invalid immediately; commands purged by sweeper. |
| Shared scholarship evidence | sources, snapshots, claims, requirements | Retained while catalogue active for audit/re-verification; no user PII | Not personal data; conflicts review history retained. |
| Security/audit logs | `audit_logs`, application/access logs | Audit retained long-term de-identified; logs proposed 30–90 days | Personal identifiers removed from audit on deletion; operational logs age out. |
| Backups | DB PITR, object versions | 30 days (deleted data leaves backups within 30 days) | Restore runbook replays deletions if restoring inside the window. |

### 10.3 Account deletion and export

- **Export (`GET /api/v1/me/export`, fresh sign-in):** machine-readable JSON/ZIP (proposed) containing profile, academic records, languages, skills, experiences, preferred fields, document metadata + short-lived download links, applications/versions/approvals/submission records, notifications, audit-relevant account activity, AI usage summary. Excludes secrets, other users' data, and internal security logs.
- **Deletion (`DELETE /api/v1/me`, fresh sign-in):** requires explicit confirmation (proposed: type email/`DELETE` confirmation); revokes sessions, extension connections, and pending commands; deletes owned rows and objects; cancels pending workflows; keeps audit entries de-identified (actor marker replaced, no email/name/IP/document content); sends confirmation email; records deletion event without personal data.
- **Deletion completion:** synchronous for DB rows; object purge + backup aging within 30 days; runbook covers restores.
- **Consent withdrawal:** revoking LLM document-processing consent stops future LLM extraction; already processed outputs remain unless deleted; optional deletion of extracted data.
- **Cookies/analytics:** only strictly necessary session + CSRF cookies in v1; no third-party advertising trackers.

## 11. Logging, monitoring, and incident response

### 11.1 Logging rules

- JSON structured logs with timestamp, level, service/component, request/correlation id, `user_id` (or keyed pseudonym where appropriate), module, action, outcome, latency; never log: passwords, session/CSRF/extension/pairing tokens, API keys, full document contents, raw LLM prompts with personal data, payment data (none), or portal page secrets/cookies.
- Audit log is append-only and separate from debug logs; only IDs and low-sensitivity metadata.
- OpenTelemetry spans/traces propagate workflow/task ids; Sentry captures exceptions with PII scrubbing.
- Log retention/access restricted via least-privilege; access to logs audited where feasible.

### 11.2 Alerts (from PDF)

| Alert | Signal / threshold (proposed initial) |
|---|---|
| Login spikes / credential stuffing | Failed login rate or lockouts per IP/account > configured baseline |
| Authorization failures | Spike in `403`/cross-user `404` attempts or RLS denials |
| Job backlog | Queue age > 5 min for high-priority queues or depth > threshold; failed-job count |
| LLM budget use | Per-user/day budget ≥ 80%/100%; abnormal cost growth |
| Source failures | Consecutive verification fetch failures or official page error rate |
| Extension/runtime failures | Submit unconfirmed events, origin rejections, revoked-token reuse attempts |
| Cost/abuse | Rate-limit `429` spikes, upload quota hits |
| Backup/DR | Backup job failures, replica lag, restore drill overdue |

### 11.3 Incident response outline

1. **Detect & triage:** alert → on-call (v1 owner); classify (account compromise, data exposure, unauthorized submission, malicious upload, provider outage, cost runaway).
2. **Contain:** revoke sessions/all sessions, revoke extension connections, disable accounts, pause queues/workflows/portal automation, rotate secrets/keys; preserve logs/audit.
3. **Eradicate & recover:** fix root cause, restore from backups if needed (replay deletions), re-verify evidence/approvals invalidated by incident.
4. **Notify:** affected student(s) and data protection authority where legally required; privacy/incident runbook and timelines to be finalized before launch (see 12).
5. **Post-incident:** blameless review, regression tests, update threat model/docs and ADRs.

## 12. Secure development and verification

- **CI gates:** secret scanning, dependency vulnerability scan (Python + npm), SAST/lint/type checks, `import-linter` module boundary rule, migration checks, contract tests, two-user isolation tests, auth/CSRF/rate-limit tests, upload/safe-fetch security tests, AI injection/evidence cases (see [10 — Development roadmap](10-development-roadmap.md)).
- **Threat-model updates:** before adding a new external integration, portal automation allowance, upload type, admin capability, or agent tool.
- **Security review checklist for PRs:** trust boundary changed? new endpoint auth/scoping/rate limit? new file type or parser? new outbound fetch? new LLM prompt/tool? audit events? logs redacted? tests added?
- **No real portal submitted to automatically in tests;** use the fake portal only.
- **Responsible disclosure / security contact:** to be added in README/policy before public launch (open item in 12).

## 13. Privacy/security limitations and dependencies

- Full TLS termination, DB/storage encryption at rest, KMS, PITR, and managed PostgreSQL/object storage are production-platform responsibilities; local Docker Compose uses dev-only secrets and local files, never real student data.
- Email verification/password-reset delivery depends on an email provider (open decision).
- LLM/search key handling assumes PDF A4 (owner/user supplies keys); if the platform later supplies keys, billing, abuse, and DPA reviews must be added.
- Compliance obligations depend on operating jurisdiction and target users (e.g., GDPR/UK GDPR, CCPA); a legal review is required before public launch.
- No system is perfectly secure; these controls must be verified by the tests and drills listed above rather than assumed.
