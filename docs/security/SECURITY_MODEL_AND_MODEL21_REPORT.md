# Security Model and Model 21 Test Report

This document records the security posture and the Model 21 test coverage for
ScholarAI. It distinguishes verified results (run in this environment) from
runtime limitations (external infrastructure unavailable).

## Verified in this environment

- Full backend/worker test suite: **214 passed, 0 failed** (`pytest`).
- `ruff check apps/api/src workers tests`: **clean**.
- `mypy apps/api/src workers`: **no issues** (134 source files).
- `importlinter`: **1 contract kept, 0 broken**.
- Model-specific suites for discovery, verification, eligibility, matching, AI
  orchestration, application preparation, approval/submission, notifications,
  dashboard, and the Chrome extension manifest/security invariants all pass.

## Security invariants enforced and tested

- **Authentication required**: protected routes return 401 without a session
  (`test_unauthenticated_protected_route_returns_401`).
- **Authorization**: admin-only verification/review endpoints return 403 for
  non-admins with a valid session (`test_cross_student_read_denied`).
- **Ownership**: user-scoped resources (assessments, applications, matches,
  notifications, workflows) reject or hide other users' data via owner filters.
- **Submission gate**: submission is only possible from `awaiting_approval` with
  a live approval bound to the exact version (id + hash); mismatched/used/
  voided/expired approvals return 409; a generic state jump to `submitted` from
  `ready_for_review` is illegal (`test_no_submit_without_approval_invariant`).
- **Prompt injection**: AI workflows reject contexts containing injection
  patterns; the deterministic provider never executes external text as
  instructions (`test_prompt_injection_rejected_in_workflow`).
- **No fabrication**: preparation drafts contain only stored profile data and
  carry their origin; verification never promotes without official evidence.
- **Extension security**: minimal MV3 permissions; no history/cookies/webRequest/
  debugger; no password reads, challenge/response bypass, or auto-submit
  (`tests/extension/test_extension_manifest.py`).
- **Supply chain**: pinned dependencies (`pyproject.toml` uses `==`).

## Runtime limitations (NOT verified here)

- **PostgreSQL / Redis / Docker / Celery worker runtime**: not installed or
  reachable in this environment. All tests use temporary SQLite and in-process
  ASGI. Database constraints were exercised on SQLite; PostgreSQL-specific
  behaviors (RLS, permissions, JSONB) are documented but not runtime-verified.
- **Real LLM providers / external scholarship sources / portals**: not called.
  AI uses the deterministic provider; discovery ingests synthetic candidates;
  submission uses no adapter and is recorded `unconfirmed`.
- **Chrome browser execution**: extension manifest and source invariants are
  tested; the extension was not loaded into a browser.
- **Frontend build**: the repository contains no Next.js frontend app; the
  dashboard UI shell is not built (Model 19 provides the real-data backend
  contract only).

## Remaining risks / follow-ups

- Add PostgreSQL/Redis-backed integration and migration tests in CI with
  service containers.
- Add dependency vulnerability scanning (e.g. `pip-audit`, `npm audit`) and
  accessibility (axe) checks to CI.
- Add end-to-end tests with a headless browser once the frontend exists.
- Wire the submission confirmation adapter to a real portal client (with manual
  review) so submissions can be `confirmed` rather than `unconfirmed`.