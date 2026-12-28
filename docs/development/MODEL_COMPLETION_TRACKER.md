# ScholarAI Model Completion Tracker (Models 01–22)

Legend: status values are Not Started / In Progress / Implemented /
Automated Tests Passed / Runtime Verified / Integrated / Blocked.
"Integrated" is only marked once verified on `develop`; Models 11–22 are
integrated on `develop` via merge `528e880`. PR merges and branch
reconciliation remain maintainer actions (see
[BRANCH_RECONCILIATION_PLAN.md](BRANCH_RECONCILIATION_PLAN.md)). Local
verification is on SQLite / in-process ASGI (no PostgreSQL/Redis/Docker);
GitHub Actions status is recorded in
[FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md).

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
| 19 | Student Dashboard | model/19-dashboard + develop | 2fd335d / 63cfbd4 (+453a076) | Implemented (backend + UI) / Tests Passed (backend + frontend) | Real-data aggregation API + Next.js dashboard + matches/applications/agents pages consuming `/dashboard/*`; metadata moved to server layouts and Vitest API-base env set in `453a076`; frontend typecheck/lint/27 Vitest tests/build pass locally and in CI |
| 20 | Notifications & Tracking | model/20-notifications | 54b2ad1 | Implemented / Tests Passed | Dedup, preferences, read state; worker task + beat registered (live Redis N/T) |
| 21 | Testing & Security | model/21-testing-security | ae88d6d | Implemented / Tests Passed | Security/regression suite + report; full suite 220 passed |
| 22 | Deployment | model/22-deployment | 6f2ab31 (+6adb6df CI/mypy fixes; 453a076/7581e95 CI fixes on develop) | Implemented (artifacts) / Tests Passed; PR #44 open (redundant, see reconciliation plan) | CI, prod compose, runbook, checklist, readiness tests; CI checkout moved to `actions/checkout@v7` (SHA-256 repo), `lint-imports` CLI used, frontend CI job added, Linux-portable test storage root; **deployment NOT executed** (N/T) |

## Cross-cutting gates (all models)

- `pytest` (full, incl. extension/deployment/worker suites): **221 passed, 0
  failed** locally on SQLite after the stabilization fixes; GitHub Actions CI
  is green on `develop` (run `52257212574`, commit `7581e95`) and PR #45
  (run `52257219025`).
- `ruff check apps/api/src workers tests`: clean.
- `mypy` (includes tests): no issues (165 source files).
- `import-linter` (`lint-imports`): 1 contract kept, 0 broken.
- Frontend (`apps/web`): clean `npm ci`, `npm run typecheck`, `npm run lint`,
  `npm test` (**27 passed**, 4 files), `npm run build` (20 static routes).
- Migration head: **0012**; metadata tables: **43**.

## Runtime limitations (global, not verified here)

- PostgreSQL (RLS/permissions/JSONB), Redis, Docker runtime, live Celery/beat:
  not available → N/T.
- Real LLM providers, external scholarship sources/portals: not called
  (deterministic provider, synthetic candidates, submission unconfirmed).
- Chrome browser execution: N/T (manifest/invariants only).
- Frontend browser end-to-end journey against a live API/PostgreSQL: N/T
  (Vitest component tests, route/build checks and API service-level tests only).

## Integration

- `develop` includes models **11–22** via merge `528e880`; stabilization fixes
  `453a076` (CI/frontend build and tests) and `7581e95` (Linux-portable test
  storage root) are on top.
- `main` is at `54f2ccb` and contains models **11–21** via PRs #33–#43 (merged
  previously, targeting main rather than develop). Model 22 is NOT on main.
- PR #45 (`develop` → `main`) is open. PR #44 (`model/22-deployment` → `main`)
  is open but its head `6adb6df` is already an ancestor of `develop`; it is
  recommended to close #44 after PR #45 lands (not done automatically).
- 01–10 were integrated into develop via PRs #20–#31.
- No force-push, history rewrite, or automatic PR merge/close was performed.
  The safe reconciliation steps are in
  [BRANCH_RECONCILIATION_PLAN.md](BRANCH_RECONCILIATION_PLAN.md).