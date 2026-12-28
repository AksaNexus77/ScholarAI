# Branch Reconciliation Plan: `main` and `develop`

Date: 2026-12-28. Status: **plan only — no merge, close, or force-push has
been performed.** PR #44 and PR #45 remain open for a maintainer to decide.

## Current state (verified via `git fetch origin`)

- Repository object format is **SHA-256** (64-character commit IDs).
- `origin/develop` integration head includes the CI/frontend stabilization
  fixes `453a076` and `7581e95` on top of `e0bd7cd`; it contains Models 01–22,
  including Model 22 (`6adb6df`, also the head of
  `origin/model/22-deployment`). CI is green on `7581e95` (run `52257212574`).
- `origin/main` is at `54f2ccb` (PR #43 merge). It contains Models 01–21 via
  PRs #33–#43 (merged to `main` instead of `develop`).
- Merge base of `origin/main` and `origin/develop`: `ae88d6d` (Model 21 tip).
- `origin/develop..origin/main`: 17 commits, all merge commits (#1–#43 history
  not present in `develop`); no unique file content on `main`.
- `origin/main..origin/develop`: 7 commits before the stabilization fixes
  (Model 22, CI/mypy fix, dashboard UI, tracking docs), plus `453a076`,
  `7581e95`, and documentation updates.
- `git merge-tree --write-tree origin/main origin/develop` is conflict-free and
  produces the **exact tree of `origin/develop`** (verified at `453a076`; the
  property must be re-verified before merging because `main` has no unique
  file content). Merging `main` into `develop` therefore adds history only and
  changes no files.
- Open PRs:
  - **PR #45** (`develop` → `main`): intended integration path for Models 01–22.
  - **PR #44** (`model/22-deployment` → `main`): head `6adb6df` is already an
    ancestor of `develop`; the PR is redundant once PR #45 lands.

## Recommended sequence (human-approved, non-destructive)

1. **Record and verify** (no remote writes):
   ```powershell
   git fetch origin
   git rev-parse origin/main origin/develop origin/model/22-deployment
   git merge-tree --write-tree origin/main origin/develop
   ```
   Confirm the merge-tree result equals `origin/develop^{tree}` and CI on
   `develop` is green.
2. **Fold `main` history into `develop`** with a normal merge (no rebase, no
   force-push):
   ```powershell
   git switch develop
   git pull --ff-only
   git merge --no-ff origin/main -m "merge: reconcile main history into develop"
   ```
   Expect zero conflicts and **no file changes** (`git diff` empty). If any
   file conflicts unexpectedly, stop and review; do not overwrite `develop`
   content blindly.
3. **Verify and push `develop` normally**:
   ```powershell
   git push origin develop
   ```
   `main` becomes an ancestor of `develop`; PR #45 updates automatically and
   its CI run checks the merge commit. Do not force-push or rewrite history.
4. **Human review and merge PR #45** (`develop` → `main`) through the normal
   GitHub UI/PR flow once CI is green. Preserve the merge commit; do not squash
   or rebase existing shared history.
5. **Do not merge PR #44.** After PR #45 is merged, a maintainer should close
   PR #44 with a note that Model 22 is included in `develop`/`main` via PR #45
   and leave the `model/22-deployment` branch intact unless intentionally
   deleted.
6. **Sync local clones** (fast-forward only):
   ```powershell
   git fetch origin
   git switch main
   git merge --ff-only origin/main
   git switch develop
   git merge --ff-only origin/develop
   ```
7. **Update tracking docs** to record the merge commit SHAs and final CI run
   IDs; mark the platform `Integrated` only after the merge actually lands.

## Explicitly avoided / rollback

- No history rewrite, rebase, or force-push on `main` or `develop`.
- No reverting the wrong-target PRs #33–#43: their changes are already part of
  `develop` and reverting would create duplicate/conflicting history.
- No automatic PR merge, close, or branch deletion.
- If step 2 goes wrong before pushing, `git merge --abort` (or reset the local
  branch to the recorded pre-merge SHA). After anything is pushed, use a normal
  revert commit rather than rewriting shared history.
- Runtime items (PostgreSQL/Redis/Docker/live workers/browser/real providers)
  remain **not verified** regardless of branch reconciliation; see
  `FINAL_ACCEPTANCE_REPORT.md` and `PRODUCTION_READINESS_CHECKLIST.md`.
