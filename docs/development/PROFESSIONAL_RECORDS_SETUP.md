# ScholarAI Professional Records Setup

Model 07 implements owner-scoped professional experiences and skills.

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/me/experiences` | List current student's experiences |
| `POST /api/v1/me/experiences` | Create an experience |
| `PATCH /api/v1/me/experiences/{id}` | Update an experience |
| `DELETE /api/v1/me/experiences/{id}` | Delete an experience |
| `GET /api/v1/me/skills` | List current student's skills |
| `POST /api/v1/me/skills` | Create a skill |
| `DELETE /api/v1/me/skills/{id}` | Delete a skill |

Write endpoints require a student session and `X-CSRF-Token`.

## Experience fields

- `kind`: work, internship, project, leadership, volunteer, publication,
  award, or other
- `title`, `organisation`, `detail`
- `start_date`, `end_date`
- `responsibilities`, `achievements`
- optional `document_id` for supporting documents

End date cannot precede start date. Supporting document ownership is enforced
by the composite foreign key `(document_id, user_id)`.

## Skills

Skill names are unique per student. The API trims names and rejects blanks.

## Migration

Alembic revision `0006` adds `responsibilities`, `achievements`, and
`document_id` to `experiences`.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_professional_records.py
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_migrations.py
cd apps/web
npm run typecheck
npm run lint
npm run test
```

Live PostgreSQL integration remains unavailable in this environment.
