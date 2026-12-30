# ScholarAI Model Completion Tracker (Models 01–22)

Legend: status values are Not Started / In Progress / Implemented /
Automated Tests Passed / Runtime Verified / Integrated / Blocked.
"Integrated" is only marked once verified on `develop`; Models 11–22 are
integrated on `develop` via merge `528e880` and on `main` via PR #45
(`8b6ab95`). Both PR #44 and PR #45 are merged/closed (2026-12-28); see
[BRANCH_RECONCILIATION_PLAN.md](BRANCH_RECONCILIATION_PLAN.md) for the
completed integration record. Local verification is on SQLite / in-process
ASGI (no PostgreSQL/Redis/Docker). GitHub Actions CI is green for the latest
post-audit code commit `6469602` (run `52671689275`), as well as `acf1072`,
`6c58786`, `cdc026c`, and `b19dd97`; `1ac37ee` failed mypy and was fixed in
`acf1072`. See [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md) for
the current audit evidence and per-model acceptance statuses.

| Model | Name | Branch | Commit | Status | Notes |
|---|---|---|---|---|---|
| 01 | Foundation | (pre-existing) | (pre-existing) | Implemented / Tests Passed / Runtime Verified (partial) | Backend factory, health, Docker, compose; Docker runtime NOT verified |
| 02 | Database | (pre-existing) | (pre-existing) | Implemented / Tests Passed | Alembic to head 0015 (44 metadata tables); Postgres RLS/permissions N/T |
| 03 | Authentication | (pre-existing) | (pre-existing) | Implemented / Tests Passed | Hashing/verification/rate limiting unit-tested; Redis/SMTP live N/T |
| 04 | Student Profiles | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 05 | Academic Fields | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 06 | Academic Records | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 07 | Professional Records | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 08 | Language Qualifications | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 09 | Documents | (pre-existing) | (pre-existing) | Implemented / Tests Passed | Upload/storage security tested |
| 10 | Profile Completion | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 11 | Scholarship Discovery | develop | 1ac37ee (+a96077f) | Implemented / Tests Passed | Controlled fixture discovery pipeline (no scraping), scheduled worker sweep, provenance, dedup, budget, API; live Celery/Redis N/T |
| 12 | Scholarship Verification | develop | 85485fc | Implemented / Tests Passed | A1 rule, evidence, expiry, review queue |
| 13 | Eligibility Assessment | develop | 6f9bdc7 (+1e1b599) | Implemented / Tests Passed | Deterministic rules, gaps, input hash; CSRF + commit regression-tested |
| 14 | Scholarship Matching | develop | 6f9bdc7 (+a7f6117) | Implemented / Tests Passed | Hard eligibility gate, ranking, re-eval persisted; CSRF + commit regression-tested |
| 15 | AI Orchestration & Agents | develop | acf1072 (+ad05feb) | Implemented / Tests Passed | Configurable provider factory (deterministic default; openai_compatible with env-only key), step validation, structured output, bounded failures/usage; live provider N/T |
| 16 | Application Preparation | develop | b19dd97 (+68e75e0) | Implemented / Tests Passed | Genuine-data drafts, versions, checklist/progress; canonical document categories and non-deleted filtering; CSRF + commit |
| 17 | Approval & Application Control | develop | 6c58786 (+fa849d7) | Implemented / Tests Passed | Admin-only review, audit trail, exact-version single-use approval, void on change; submit = unconfirmed (no adapter) |
| 18 | Chrome Extension | develop | 94b3804 | Implemented / Tests Passed (manifest+invariants) | MV3 built; not loaded in a browser (N/T) |
| 19 | Student Dashboard | develop | 63cfbd4 (+453a076, 6469602) | Implemented (backend + UI) / Tests Passed (backend + frontend) | Real-data aggregation API + Next.js dashboard/matches/applications/agents pages; metadata in server layouts; Vitest API-base env; GET requests no longer require CSRF; typecheck/lint/28 Vitest tests/build pass locally; browser E2E N/T |
| 20 | Notifications & Tracking | develop | cdc026c (+54b2ad1) | Implemented / Tests Passed | Dedup, preferences, persistent read state, aligned kind validation, real deadline-reminder task + valid Beat envelope; live Redis/Celery N/T |
| 21 | Testing & Security | develop | ae88d6d | Implemented / Tests Passed | Security/regression suite + report; full suite 258 passed locally; latest CI N/T |
| 22 | Deployment | develop | 6f2ab31 (+6adb6df, 453a076, 7581e95) | Implemented (artifacts) / Tests Passed | CI workflow (checkout@v7, lint-imports, frontend job), prod compose override, runbook, readiness checklist, readiness tests; latest CI status N/T; **deployment NOT executed** (N/T) |

## Cross-cutting gates (all models)

- `pytest` (full, incl. api/workers/infrastructure/extension/deployment):
  **258 passed, 0 failed** locally on SQLite (2026-12-30 audit).
- `ruff check apps/api/src workers tests`: clean.
- `mypy` (pyproject, incl. tests): no issues (168 source files).
- `import-linter` (`lint-imports`): 1 contract kept, 0 broken (invoked via
  `importlinter.cli.lint_imports_command`; console entry point absent locally).
- Frontend (`apps/web`): `npm run typecheck`, `npm run lint`, `npm test`
  (**28 passed**, 4 files), `npm run build` (20 static routes) pass locally.
- Migration head: **0015**; metadata tables: **44**; offline SQL and downgrade
  tests pass (`test_migrations.py`/`test_database_schema.py`).
- GitHub Actions CI: latest code commit `6469602` is green (run
  `52671689275`); `acf1072`, `6c58786`, `cdc026c`, and `b19dd97` are green;
  `1ac37ee` failed mypy and was fixed in `acf1072`.

## Runtime limitations (global, not verified here)

- PostgreSQL (RLS/permissions/JSONB), Redis, Docker runtime, live Celery/beat:
  not available → N/T.
- Real LLM providers and external scholarship sources/portals: not called.
  Model 15 defaults to the deterministic provider and its OpenAI-compatible
  adapter is unit-tested, but no live call was verified; Model 11 uses the
  controlled fixture source adapter and its scheduled worker task was tested
  in-process only (no scraping). Submission remains unconfirmed.
- Chrome browser execution: N/T (manifest/invariants only).
- Frontend browser end-to-end journey against a live API/PostgreSQL: N/T
  (Vitest component tests, route/build checks and API service-level tests only).

## Integration

- Both PR #44 and PR #45 are **merged/closed** (2026-12-28). PR #45 merged
  `develop` into `main` at
  `8b6ab957cfdeb27728e8752250db2aa02206fad61f6e9db24ce69bcc6363a9d1`
  (parents `54f2ccb` + `dfb66a0`); PR #44 (`model/22-deployment` → `main`) was
  also merged/closed, with head `6adb6df` already contained via `528e880`.
- `main` is untouched at
  `87f0a41389fb8d931da0595d15aba299ffe88aaf2d210a7b0b9b1455bd0897ab`.
  `develop` is 7 commits ahead of `main` at `6469602` (audit fixes `1ac37ee`,
  `acf1072`, `6c58786`, `cdc026c`, `6f9bdc7`, `b19dd97`, `6469602`), with 0
  commits missing from `main` and all work kept on `develop`.
- No force-push, history rewrite, branch deletion, or `main` modification was
  performed. [BRANCH_RECONCILIATION_PLAN.md](BRANCH_RECONCILIATION_PLAN.md) is
  the completed historical record.
