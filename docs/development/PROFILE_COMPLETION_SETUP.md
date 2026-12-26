# ScholarAI Profile Completion Setup

Model 10 calculates profile completion and discovery readiness from persisted
data.

## API

`GET /api/v1/me/profile-completion` requires a student session.

The response includes:

- `overall_percentage`
- `ready_for_discovery`
- per-section `required`, `complete`, `percentage`, and `missing_fields`

Sections:

- `personal` (required)
- `academic` (required)
- `professional` (optional)
- `language` (optional)
- `documents` (optional)

## Readiness

Discovery readiness is true only when personal and academic sections are
complete. Professional, language, and document sections remain optional.

## Calculation

Completion is derived on every request from persisted profile, academic,
professional, language, and document rows. No cached completion state is
written. Updates therefore reassess automatically.

The `documents` public interface exposes only minimal document summaries to
the `profiles` module. Cross-module private repository access is not used.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_profile_completion.py
cd apps/web
npm run typecheck
npm run lint
npm run test
```

Live PostgreSQL integration remains unavailable in this environment.
