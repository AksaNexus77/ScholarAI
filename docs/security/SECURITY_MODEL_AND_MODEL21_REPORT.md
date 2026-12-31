# Security Model and Model 21 Test Report

This document records the security posture and the Model 21 test coverage for
ScholarAI. It distinguishes verified results (run in this environment) from
runtime limitations (external infrastructure unavailable).

## Verified in this environment

- Full backend/worker test suite: **267 passed, 0 failed**, 4 non-failing warnings (Starlette TestClient deprecation and duplicate Celery test-task names; `pytest`, SQLite/in-process ASGI, 2026-12-31 follow-up audit); worker suite **44 passed**.
- `ruff check apps/api/src workers tests`: **clean**; all changed backend files pass `ruff format --check` (repo-wide check still flags 16 pre-existing untouched files).
- `mypy`: **no issues** (168 source files).
- `importlinter`: **1 contract kept, 0 broken**; `pip check`: no broken requirements.
- Worker registration/routing/Beat validated in-process (3 tasks, 7 routes, 2 Beat jobs).
- Frontend (`apps/web/`): typecheck, lint, **28 Vitest tests**, production build (20 static pages); `npm run format:check` still flags 62 pre-existing files. GitHub Actions CI is green through pushed `develop` HEAD `896e787`: run `52996922535` on `cc0d691` and run `52997345414` on `896e787` both succeeded for all five jobs (`backend`, `workers`, `frontend`, `extension`, `docker-build`); edits after `896e787` are not yet CI-confirmed.
- Model-specific suites for discovery, verification, eligibility, matching, AI
  orchestration, application preparation, approval/submission, notifications,
  dashboard, and the Chrome extension manifest/security invariants all pass,
  including regressions for canonical v1 routes, filtered notification totals,
  complete dashboard match fields, expired approval rotation/audit, deadline
  timezone handling, workflow-list limits, discovery list limits, AI
  non-terminal rerun skipping of succeeded tasks, notification admin
  contract/authorization, and dedupe precedence over preference gating.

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
  AI defaults to the deterministic provider; an OpenAI-compatible adapter is
  implemented and unit-tested but no live provider call was verified.
  Discovery ingests controlled fixture candidates (no scraping); submission
  uses no portal adapter and is recorded `unconfirmed`.
- **Chrome browser execution**: extension manifest and source invariants are
  tested; the extension was not loaded into a browser.
- **Frontend browser E2E**: the Next.js frontend builds and its 28 Vitest tests
  pass, but no browser E2E journey against a live API/PostgreSQL has been run.

## Remaining risks / follow-ups

- Add PostgreSQL/Redis-backed integration and migration tests in CI with
  service containers.
- Add dependency vulnerability scanning (e.g. `pip-audit`, `npm audit`) and
  accessibility (axe) checks to CI.
- Add end-to-end tests with a headless browser against a live API/PostgreSQL.
- Wire the submission confirmation adapter to a real portal client (with manual
  review) so submissions can be `confirmed` rather than `unconfirmed`.