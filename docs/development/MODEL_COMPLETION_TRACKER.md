# ScholarAI Model Completion Tracker (Models 01–22)

Legend: status values are Not Started / In Progress / Implemented /
Automated Tests Passed / Runtime Verified / Integrated / Blocked.
"Integrated" is only marked once verified on `develop`; Models 11–22 are
integrated on `develop` via merge `528e880` and on `main` via PR #45
(`8b6ab95`). Both PR #44 and PR #45 are merged/closed (2026-12-28); see
[BRANCH_RECONCILIATION_PLAN.md](BRANCH_RECONCILIATION_PLAN.md) for the
completed integration record. Local verification is on SQLite / in-process
ASGI (no PostgreSQL/Redis/Docker); GitHub Actions status is recorded in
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
| 21 | Testing & Security | model/21-testing-security | ae88d6d | Implemented / Tests Passed | Security/regression suite + report; full suite 221 passed |
| 22 | Deployment | model/22-deployment | 6f2ab31 (+6adb6df CI/mypy fixes; 453a076/7581e95 CI fixes on develop) | Implemented (artifacts) / Tests Passed; PR #44 merged/closed | CI, prod compose, runbook, checklist, readiness tests; CI checkout moved to `actions/checkout@v7` (SHA-256 repo), `lint-imports` CLI used, frontend CI job added, Linux-portable test storage root; **deployment NOT executed** (N/T) |

## Cross-cutting gates (all models)

- `pytest` (full, incl. extension/deployment/worker suites): **221 passed, 0
  failed** locally on SQLite after the stabilization fixes; GitHub Actions CI
  is green on `develop` at `dfb66a0` (push run `52257692977`, PR #45 run
  `52257700677`; earlier runs `52257212574`/`52257219025` covered `7581e95`).
- `ruff check apps/api/src workers tests`: clean.
- `mypy` (includes tests): no issues (165 source files).
- `import-linter` (`lint-imports`): 1 contract kept, 0 broken.
- Frontend (`apps/web`): clean `npm ci`, `npm run typecheck`, `npm run lint`,
  `npm test` (**27 passed**, 4 files), `npm run build` (20 static routes).
- Migration head: **0012**; metadata tables: **43**.

## Runtime limitations (global, not verified here)

- PostgreSQL (RLS/permissions/JSONB), Redis, Docker runtime, live Celery/beat:
  not available → N/T.
- Real LLM providers, external scholarship sources/portals: not called.
  Model 15 provider abstraction is only exercised through the deterministic
  provider; Model 11 has a worker ingest endpoint and synthetic candidates but
  no scheduled/background ingestion task yet; submission remains unconfirmed.
- Chrome browser execution: N/T (manifest/invariants only).
- Frontend browser end-to-end journey against a live API/PostgreSQL: N/T
  (Vitest component tests, route/build checks and API service-level tests only).

## Integration

- Both PR #44 and PR #45 are **merged/closed** (2026-12-28). PR #45 merged
  `develop` into `main` at
  `8b6ab957cfdeb27728e8752250db2aa02206fad61f6e9db24ce69bcc6363a9d1`
  (parents `54f2ccb` + `dfb66a0`); PR #44 (`model/22-deployment` → `main`) was
  also merged/closed, with head `6adb6df` already contained via `528e880`.
- `develop` is at
  `dfb66a0f0fc1e85c1173630c63da9b53d5e131a29bb5ac5e135d72750ff51475`
  (plus any docs-only follow-up), including models **11–22** via merge
  `528e880` and stabilization fixes `453a076` (CI/frontend build and tests),
  `7581e95` (Linux-portable test storage root), and `dfb66a0` (docs).
- At integration completion `main` is 18 commits ahead of `develop`, with 0
  commits missing from `main` and the same tree. 01–10 were integrated into
  develop via PRs #20–#31; 11–21 via PRs #33–#43 (previously targeted at main)
  and all 11–22 via PR #45.
- No force-push, history rewrite, or branch deletion was performed.
  [BRANCH_RECONCILIATION_PLAN.md](BRANCH_RECONCILIATION_PLAN.md) is the
  completed historical record; no further branch merge is required.