# Branch Reconciliation Record: `main` and `develop`

Date: 2026-12-28. Status: **completed / historical record.** Both PR #44 and
PR #45 were merged/closed by the maintainer on 2026-12-28 (GitHub merge times:
PR #45 `08:38:09Z`, PR #44 `08:38:10Z`). No further branch merge, PR action, or
branch deletion is pending.

## Final integration state (verified via `git fetch origin`)

- Repository object format: **SHA-256** (64-character commit IDs).
- `develop`: `dfb66a0f0fc1e85c1173630c63da9b53d5e131a29bb5ac5e135d72750ff51475`
  — includes Models 01–22 (merge `528e880`) and stabilization commits
  `453a076` (CI/frontend build and tests), `7581e95` (Linux-portable test
  storage root), and `dfb66a0` (tracking docs + reconciliation plan).
- `main`: `8b6ab957cfdeb27728e8752250db2aa02206fad61f6e9db24ce69bcc6363a9d1`
  — merge commit of PR #45 (parents `54f2ccb` + `dfb66a0`), containing the same
  tree as `develop` (`5e5e80f08ffedb95ec6f197a1fefa0c650062234c98f048e02e8d06e9cc4d518`).
- Branch comparison at integration completion: `main` is 18 commits ahead of
  `develop`; `develop` has 0 commits missing from `main` (the 18 are the merge
  history from PRs #33–#45). Content is identical.
- PR #45 (`develop` → `main`): **merged**, merge commit `8b6ab95`, bringing
  Models 01–22, dashboard UI, stabilization fixes, and docs to `main`.
- PR #44 (`model/22-deployment` → `main`): **merged/closed**. Its head
  `6adb6df` was already contained in `develop` via `528e880` and reached `main`
  through PR #45; the merge record points to `528e880` and adds no unique
  content.
- CI on the final documented code state (`dfb66a0`): **green** — push run
  `52257692977` and PR #45 run `52257700677` passed all jobs (backend, workers,
  extension, frontend, docker-build). Earlier green runs `52257212574` and
  `52257219025` covered `7581e95`. The `ci.yml` workflow triggers on `develop`
  pushes and pull requests; the PR #45 merge commit on `main` has no separate
  workflow run, but shares the exact tree tested on `develop`.
- Documentation-only follow-up commits may sit on top of `develop`/`main`;
  they do not change the verified code state.

## Remaining verification gaps (unchanged by integration)

- PostgreSQL runtime, RLS, roles/permissions, JSONB: **not verified**.
- Redis runtime: **not verified**.
- Live Celery workers and Beat against Redis: **not verified**.
- Docker Compose full runtime and production deployment: **not verified / not
  performed**.
- Real LLM provider calls: **not verified**. Model 15 has the configurable
  provider factory (deterministic default; OpenAI-compatible adapter with
  env-only `LLM_API_KEY`) unit-tested, but no live provider call was verified.
- External scholarship-source integrations: **not verified**. Model 11
  implements the controlled fixture discovery pipeline, provenance/dedup/budget
  behavior, API, and scheduled worker sweep (no scraping); live external source
  integrations and live Celery/Redis remain unverified.
- Latest post-audit code state and CI status are recorded in the post-audit
  update below and in [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md).
- Chrome extension in a real browser: **not verified** (manifest/invariants
  tests only).
- Full browser-based student journey against a live API/PostgreSQL: **not
  verified**.
- Actual scholarship submission: **unavailable**; remains `unconfirmed`.

See [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md) and
[PRODUCTION_READINESS_CHECKLIST.md](../deployment/PRODUCTION_READINESS_CHECKLIST.md).

## Post-audit update (2026-12-31)

- Local `main` remains untouched at
  `87f0a41389fb8d931da0595d15aba299ffe88aaf2d210a7b0b9b1455bd0897ab`
  (0 ahead/16 behind `origin/main`). Remote `origin/main` is
  `ebc59e756a96a51f7aacf409507a0e845097bab6c3d79ab3cab4be6ae473f058`
  (`Merge pull request #47 from AksaNexus77/develop`); existing PR #46 (`36a7f9b`)
  and PR #47 (`ebc59e7`) merges are on `origin/main` but not on `develop`.
- At the audit snapshot before this docs commit, `develop` and `origin/develop`
  are identical at `896e787` (`docs: record CI success for final audit fixes`):
  18 commits ahead of local `main` (`87f0a41`) and 4 ahead/2 behind `origin/main`
  (`ebc59e7`, merge base `ee1e48f`). The 18 commits include seven prior audit
  fixes (`1ac37ee` Model 11 controlled discovery, `acf1072` Model 15
  configurable provider, `6c58786` Model 17 approval controls, `cdc026c`
  notifications/deadline-reminder fixes, `6f9bdc7` assessment/matching CSRF and
  commit, `b19dd97` application preparation CSRF and document categories,
  `6469602` web GET CSRF fix), docs reconciliation `38f5887`, five follow-up
  fixes (`e2a83c1` canonical notification/dashboard routes + filtered totals,
  `27758cc` full dashboard match fields, `d14792e` expired approval
  rotation/audit, `b2cf616` deadline timezone/limit bounds, `57d93be` discovery
  list limit), docs evidence `ee1e48f`, two final fixes (`5943620` AI
  non-terminal rerun skips succeeded tasks, `0ca4cf9` canonical notifications
  admin dependency/payload and dedupe precedence), docs/CI evidence `cc0d691`,
  and docs/CI evidence `896e787`. This documentation reconciliation is
  committed on `develop` after `896e787`, leaving local `main` and remote refs
  unchanged.
- Latest confirmed CI results: **success** on prior code commit `6469602` (run
  `52671689275`), on `ee1e48f` (runs `52990332068` / `52991606678`), on
  `cc0d691` (run `52996922535`), and on `896e787` (run `52997345414`); the
  latest runs succeeded for all five jobs (`backend`, `workers`, `frontend`,
  `extension`, `docker-build`). `acf1072`, `6c58786`, `cdc026c`, and `b19dd97`
  also passed; `1ac37ee` failed mypy and was fixed in `acf1072`. Edits after
  `896e787` are not yet CI-confirmed. No new PR was opened by this audit.
- Global runtime gaps (PostgreSQL/Redis/Docker/Celery/Beat, live LLM/external
  sources, Chrome execution, browser E2E, production deployment, real
  submission) remain NOT VERIFIED; see the final acceptance report.

## Historical note

The earlier draft plan (merge `main` into `develop`, push, then merge PR #45,
close #44) was superseded by the maintainer's direct merges of PR #45 and
PR #44 on 2026-12-28. Do not repeat that procedure. No history rewrite,
force-push, or branch deletion was performed, and none is required.
