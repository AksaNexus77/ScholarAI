# ScholarAI Academic Records Setup

Model 06 implements owner-scoped academic records.

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/me/academic-records` | List current student's records |
| `POST /api/v1/me/academic-records` | Create a record |
| `PATCH /api/v1/me/academic-records/{id}` | Update one record |
| `DELETE /api/v1/me/academic-records/{id}` | Delete one record |

Create, update, and delete require a student session and `X-CSRF-Token`.
Every record is filtered by `user_id`; another user's record is not returned.

## Fields

- `level`: `bachelors`, `masters`, or `other`
- `qualification`, `institution`, `department`, `major`
- `grade`, `scale`, `grading_system`, `grade_label`
- `year`, `start_date`, `end_date`
- `graduation_status`
- `achievements`
- `is_current`

Supported grading systems are `gpa`, `percentage`, `letter`, and `custom`.
The API does not convert grades between systems. Numeric grade and scale are
stored as exact `numeric` values; a custom label is available for letter or
institution-specific grades.

## Validation

- Grade and scale must be provided together.
- Grade cannot exceed scale.
- Scale must be positive.
- End date cannot precede start date.
- Graduation status and grading system are constrained.

## Migration

Alembic revision `0005` adds:

- `qualification`
- `grading_system`
- `grade_label`
- `start_date`
- `end_date`
- `graduation_status`
- `achievements`

Existing rows receive `custom` grading and `in_progress` status.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_academic_records.py
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_migrations.py
cd apps/web
npm run typecheck
npm run lint
npm run test
```

Live PostgreSQL integration remains unavailable in this environment.
