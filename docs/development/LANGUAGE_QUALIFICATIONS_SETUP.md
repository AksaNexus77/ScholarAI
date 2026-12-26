# ScholarAI Language Qualifications Setup

Model 08 implements owner-scoped language test qualifications.

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/me/languages` | List current student's qualifications |
| `POST /api/v1/me/languages` | Create a qualification |
| `PATCH /api/v1/me/languages/{id}` | Update a qualification |
| `DELETE /api/v1/me/languages/{id}` | Delete a qualification |

Write endpoints require a student session and `X-CSRF-Token`.

## Fields

- `language`
- `test`: IELTS, TOEFL, PTE, Duolingo, or other
- `scores` and `component_scores`
- `overall_score`
- `taken_on`, `expires_on`
- `verification_status`
- optional `document_id`

The API stores exact numeric scores without converting between test scales.
Expiry cannot precede test date. A negative overall score is rejected.

## Migration

Alembic revision `0007` adds language, overall/component scores,
verification status, and date constraints.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_language_qualifications.py
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_migrations.py
cd apps/web
npm run typecheck
npm run lint
npm run test
```

Live PostgreSQL integration remains unavailable in this environment.
