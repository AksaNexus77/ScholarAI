# ScholarAI Model Completion Tracker (Models 01–22)

Legend: status values are Not Started / In Progress / Implemented /
Automated Tests Passed / Runtime Verified / Integrated / Blocked.
"Integrated" is only marked once verified on `develop`; Models 11–22 are
integrated on `develop` via merge `528e880` and on `main` via PR #45
(`8b6ab95`). Both PR #44 and PR #45 are merged/closed (2026-12-28); see
[BRANCH_RECONCILIATION_PLAN.md](BRANCH_RECONCILIATION_PLAN.md) for the
completed integration record. Local verification is on SQLite / in-process
ASGI (no PostgreSQL/Redis/Docker). GitHub Actions CI was green on prior
post-audit code commit `6469602` (run `52671689275`), as well as `acf1072`,
`6c58786`, `cdc026c`, and `b19dd97`; `1ac37ee` failed mypy and was fixed in
`acf1072`. Fix commits `e2a83c1..57d93be` and docs commit `ee1e48f` passed CI
(runs `52990332068` and `52991606678`), follow-up fixes `5943620`,
`0ca4cf9` plus docs commit `cc0d691` passed CI run `52996922535`, and docs
commit `896e787` passed run `52997345414` (both latest runs succeeded for all
five jobs). Edits after `896e787` are not yet CI-confirmed. See
[FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md) for the current audit
evidence and per-model acceptance statuses.

| Model | Name | Branch | Commit | Status | Notes |
|---|---|---|---|---|---|
| 01 | Foundation | (pre-existing) | (pre-existing) | Implemented / Tests Passed / Runtime Verified (partial) | Backend factory, health, Docker, compose; Docker runtime NOT verified |
| 02 | Database | (pre-existing) | (pre-existing) | Implemented / Tests Passed | Alembic to head 0015 (44 metadata tables); 8 migration/schema tests pass; Postgres RLS/permissions N/T |
| 03 | Authentication | (pre-existing) | (pre-existing) | Implemented / Tests Passed | Hashing/verification/rate limiting unit-tested; Redis/SMTP live N/T |
| 04 | Student Profiles | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 05 | Academic Fields | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 06 | Academic Records | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 07 | Professional Records | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 08 | Language Qualifications | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 09 | Documents | (pre-existing) | (pre-existing) | Implemented / Tests Passed | Upload/storage security tested |
| 10 | Profile Completion | (pre-existing) | (pre-existing) | Implemented / Tests Passed | |
| 11 | Scholarship Discovery | develop | 1ac37ee (+a96077f, 57d93be) | Implemented / Tests Passed | Controlled fixture discovery pipeline (no scraping), scheduled worker sweep, provenance, dedup, budget, API; list_run limit propagated; live Celery/Redis N/T |
| 12 | Scholarship Verification | develop | 85485fc | Implemented / Tests Passed | A1 rule, evidence, expiry, review queue |
| 13 | Eligibility Assessment | develop | 6f9bdc7 (+1e1b599) | Implemented / Tests Passed | Deterministic rules, gaps, input hash; CSRF + commit regression-tested |
| 14 | Scholarship Matching | develop | 6f9bdc7 (+a7f6117) | Implemented / Tests Passed | Hard eligibility gate, ranking, re-eval persisted; CSRF + commit regression-tested |
| 15 | AI Orchestration & Agents | develop | acf1072 (+ad05feb, b2cf616, 5943620) | Implemented / Tests Passed | Configurable provider factory (deterministic default; openai_compatible with env-only key), step validation, structured output, bounded failures/usage; naive/aware deadline handling, workflow limit bounds, and non-terminal rerun skipping of succeeded tasks fixed; live provider N/T |
| 16 | Application Preparation | develop | b19dd97 (+68e75e0) | Implemented / Tests Passed | Genuine-data drafts, versions, checklist/progress; canonical document categories and non-deleted filtering; CSRF + commit |
| 17 | Approval & Application Control | develop | 6c58786 (+fa849d7, d14792e) | Implemented / Tests Passed | Admin-only review, audit trail, exact-version single-use approval, void on change, expired-approval rotation/audit; SQLite partial index parity; submit = unconfirmed (no adapter) |
| 18 | Chrome Extension | develop | 94b3804 | Implemented / Tests Passed (manifest+invariants) | MV3 built; not loaded in a browser (N/T) |
| 19 | Student Dashboard | develop | 63cfbd4 (+453a076, 6469602, e2a83c1, 27758cc) | Implemented (backend + UI) / Tests Passed (backend + frontend) | Real-data aggregation API + Next.js dashboard/matches/applications/agents pages; canonical `/api/v1/dashboard/*` paths; complete owner-scoped match fields; metadata in server layouts; Vitest API-base env; GET requests no longer require CSRF; typecheck/lint/28 Vitest tests/build pass locally; browser E2E N/T |
| 20 | Notifications & Tracking | develop | cdc026c (+54b2ad1, e2a83c1, 0ca4cf9) | Implemented / Tests Passed | Dedup, preferences, persistent read state, aligned kind validation, canonical mounted notification paths, filtered unread totals, canonical admin dependency/plain admin payload contract, dedupe precedence over preference gating, real deadline-reminder task + valid Beat envelope; live Redis/Celery N/T |
| 21 | Testing & Security | develop | ae88d6d (+ audit fixes) | Implemented / Tests Passed | Security/regression suite + report; full suite **267 passed** locally; CI green through `896e787` (runs `52996922535` / `52997345414`, all five jobs) |
| 22 | Deployment | develop | 6f2ab31 (+6adb6df, 453a076, 7581e95) | Implemented (artifacts) / Tests Passed | CI workflow (checkout@v7, lint-imports, frontend job), prod compose override, runbook, readiness checklist, readiness tests; CI confirmed through `896e787` (runs `52996922535` / `52997345414`); **deployment NOT executed** (N/T) |

## Cross-cutting gates (all models)

- `pytest` (full, incl. api/workers/infrastructure/extension/deployment):
  **267 passed, 0 failed**, 4 non-failing warnings locally on SQLite
  (2026-12-31 follow-up audit); worker-only suite **44 passed**.
- `ruff check apps/api/src workers tests`: clean; all changed backend files pass
  `ruff format --check`; repo-wide `ruff format --check` still flags 16
  pre-existing untouched files.
- `mypy` (pyproject, incl. tests): no issues (168 source files).
- `import-linter` (`lint-imports`): 1 contract kept, 0 broken (invoked via
  `importlinter.cli.lint_imports_command`; console entry point absent locally).
- `pip check`: no broken requirements.
- Worker registration/routing/Beat validated in-process: 3 worker tasks
  (`system.ping`, `notifications.deadline_reminders`,
  `research.run_discovery`), 7 queue routes, and Beat jobs `deadline-reminders`
  + `discovery-refresh`.
- Frontend (`apps/web`): `npm run typecheck`, `npm run lint`, `npm test`
  (**28 passed**, 4 files), `npm run build` (20 static pages) pass locally;
  `npm run format:check` still flags 62 pre-existing files (CRLF/style drift).
- Migration head: **0015**; metadata tables: **44**; 8 migration/schema tests
  pass (`test_migrations.py`/`test_database_schema.py`, including offline SQL
  and downgrade coverage).
- GitHub Actions CI: prior code commit `6469602` is green (run `52671689275`);
  `acf1072`, `6c58786`, `cdc026c`, and `b19dd97` are green; `1ac37ee` failed
  mypy and was fixed in `acf1072`; fixes `e2a83c1..57d93be` and docs `ee1e48f`
  passed CI (runs `52990332068` / `52991606678`, all five jobs); follow-up
  fixes `5943620`, `0ca4cf9` plus docs `cc0d691` passed CI run `52996922535`,
  and docs `896e787` passed run `52997345414` (both latest runs succeeded for
  all five jobs); edits after `896e787` are not yet CI-confirmed.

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
- Local `main` is untouched at
  `87f0a41389fb8d931da0595d15aba299ffe88aaf2d210a7b0b9b1455bd0897ab`
  (0 ahead/16 behind `origin/main`). Remote `origin/main` is
  `ebc59e756a96a51f7aacf409507a0e845097bab6c3d79ab3cab4be6ae473f058`
  (`Merge pull request #47 from AksaNexus77/develop`), containing merges
  `36a7f9b` (PR #46) and `ebc59e7` (PR #47) that are not in `develop`.
- At the audit snapshot before this docs commit, `develop` and `origin/develop`
  are identical at `896e787` (`docs: record CI success for final audit fixes`),
  18 commits ahead of local `main` (`87f0a41`) and 4 ahead/2 behind `origin/main`
  (`ebc59e7`, merge base `ee1e48f`). The 18 commits: seven prior audit fixes
  (`1ac37ee`, `acf1072`, `6c58786`, `cdc026c`, `6f9bdc7`, `b19dd97`, `6469602`),
  docs reconciliation `38f5887`, five follow-up fixes (`e2a83c1`, `27758cc`,
  `d14792e`, `b2cf616`, `57d93be`), docs evidence `ee1e48f`, two final fixes
  (`5943620`, `0ca4cf9`), docs/CI evidence `cc0d691`, and docs/CI evidence
  `896e787`. This documentation reconciliation is committed on `develop` after
  `896e787`, leaving local `main` and remote refs unchanged.
- No force-push, history rewrite, branch deletion, or `main` modification was
  performed. [BRANCH_RECONCILIATION_PLAN.md](BRANCH_RECONCILIATION_PLAN.md) is
  the completed historical record.
