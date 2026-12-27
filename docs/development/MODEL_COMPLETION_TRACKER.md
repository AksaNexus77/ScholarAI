# ScholarAI Model Completion Tracker (Models 01–22)

Legend: status values are Not Started / In Progress / Implemented /
Automated Tests Passed / Runtime Verified / Integrated / Blocked.
"Integrated" is only marked once verified on `develop`. Per the working rules,
PRs to `develop` are opened/merged outside this agent (no `gh`/token in the
environment), so Integration status below is "Branch pushed; PR to develop
pending" unless stated otherwise. Runtime verification here is on SQLite /
in-process ASGI (no PostgreSQL/Redis/Docker).

| Model | Name | Branch | Commit | Status | Notes |
|---|---|---|---|---|---|
| 01 | Foundation | (pre-existing) | (pre-existing) | Implemented / Tests Passed / Runtime Verified (partial) | Backend factory, health, Docker, compose; Docker runtime NOT verified |
| 02 | Database | (pre-existing) | (pre-existing) | Implemented / Tests Passed | Alembic to head 0012; Postgres RLS/permissions N/T |
| 03 | Authentication | (pre-existing) | (pre-existing) | Implemented / Tests Passed | Hashing/verification/rate limiting unit-tested |
| 04 | Student Profiles | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 05 | Academic Fields | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 06 | Academic Records | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 07 | Professional Records | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 08 | Language Qualifications | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 09 | Documents | (pre-existing) | (pre-existing) | Implemented / Tests Passed | Upload/storage security tested |
| 10 | Profile Completion | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 11 | Scholarship Discovery | model/11-discovery | a96077f | Implemented / Tests Passed | Registry, filters, dedup, API; worker ingest endpoint only (no background task yet) |
| 12 | Scholarship Verification | model/12-verification | 85485fc | Implemented / Tests Passed | A1 rule, evidence, expiry, review queue |
| 13 | Eligibility Assessment | model/13-eligibility | 1e1b599 | Implemented / Tests Passed | Deterministic rules, gaps, input hash |
| 14 | Scholarship Matching | model/14-matching | a7f6117 | Implemented / Tests Passed | Hard eligibility gate, ranking, re-eval |
| 15 | AI Orchestration & Agents | model/15-ai-orchestration | ad05feb | Implemented / Tests Passed | Tools/permissions/retries/audit/injection defense; deterministic provider (no LLM call) |
| 16 | Application Preparation | model/16-application-prep | 68e75e0 | Implemented / Tests Passed | Genuine-data drafts, versions, checklist/progress |
| 17 | Approval & Application Control | model/17-approval-control | fa849d7 | Implemented / Tests Passed | Exact-version approval, single-use, void on change; submit = unconfirmed (no adapter) |
| 18 | Chrome Extension | model/18-chrome-extension | 94b3804 | Implemented / Tests Passed (manifest+invariants) | MV3 built; not loaded in a browser (N/T) |
| 19 | Student Dashboard | model/19-dashboard + develop | 2fd335d / 63cfbd4 | Implemented (backend + UI) / Tests Passed (backend) / typecheck clean (web) | Real-data aggregation API + Next.js dashboard + matches/applications/agents pages consuming `/dashboard/*`; vitest runner blocked by pre-existing tooling (pages.test.tsx fails identically) |
| 20 | Notifications & Tracking | model/20-notifications | 54b2ad1 | Implemented / Tests Passed | Dedup, preferences, read state; worker task + beat registered (live Redis N/T) |
| 21 | Testing & Security | model/21-testing-security | ae88d6d | Implemented / Tests Passed | Security/regression suite + report; full suite 220 passed |
| 22 | Deployment | model/22-deployment | 6f2ab31 (+6adb6df CI/mypy fixes) | Implemented (artifacts) / Tests Passed; PR #44 open | CI, prod compose, runbook, checklist, readiness tests; **deployment NOT executed** (N/T) |

## Cross-cutting gates (all models)

- `pytest` (full, incl. extension/deployment/worker suites): **220 passed, 0 failed**.
- `ruff check apps/api/src workers tests`: clean.
- `mypy apps/api/src workers`: no issues (134 source files).
- `importlinter`: 1 contract kept, 0 broken.
- Migration head: **0012**; metadata tables: **43**.

## Runtime limitations (global, not verified here)

- PostgreSQL (RLS/permissions/JSONB), Redis, Docker runtime, live Celery/beat:
  not available → N/T.
- Real LLM providers, external scholarship sources/portals: not called
  (deterministic provider, synthetic candidates, submission unconfirmed).
- Chrome browser execution: N/T (manifest/invariants only).
- Frontend vitest runner: broken by a pre-existing `magic-string`/`vitest`
  ESM resolution failure (affects the pre-existing `pages.test.tsx`), so
  frontend tests could not execute here; frontend `tsc --noEmit` is clean and
  the dashboard UI is implemented (develop 63cfbd4).
  (Model 19 backend contract only).

## Integration

- `develop` is now at **528e880** and includes models **11–22** (merge of
  `model/22-deployment`, which stacks 11–22 and the CI/mypy fix `6adb6df`).
- `main` is at `54f2ccb` and contains models **11–21** via PRs #33–#43 (merged
  previously, targeting main rather than develop). Model 22 is NOT on main; PR
  #44 is open and now includes the CI/mypy fixes.
- 01–10 were integrated into develop via PRs #20–#31.
- No force-push or history rewrite was performed. Reconciling `main` vs
  `develop` (the wrong-target merges on main) is a maintainer decision.