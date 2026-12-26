# ScholarAI Academic Fields Setup

Model 05 implements the four-level academic taxonomy and student preferences.

## Architecture

- `profiles` owns `academic_fields` and `preferred_fields`.
- Shared taxonomy rows are read-only for students.
- Preferences are owner-scoped and atomically replaced.
- AI recommendations are not written by this module.
- The repository filters by `user_id`; PostgreSQL RLS remains defense in depth.

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/fields?q=&level=&parent_id=&cursor=&limit=` | Search taxonomy |
| `GET /api/v1/me/preferred-fields` | List current preferences |
| `PUT /api/v1/me/preferred-fields` | Atomically replace preferences |

The search endpoint accepts `category`, `discipline`, `specialization`, or
`sub_specialization`. `parent_id` navigation is validated. Preference writes
require a student session and `X-CSRF-Token`.

## Preference payload

```json
{
  "fields": ["uuid"],
  "custom_fields": ["Climate adaptation policy"]
}
```

Duplicate field ids and case-insensitive custom names are rejected. A field
preference and a custom preference are mutually exclusive at the row level.

## Seed taxonomy

Alembic revision `0004` seeds:

```text
Computer Science
├── Artificial Intelligence
│   └── Machine Learning
│       └── Deep Learning
├── Software Engineering
├── Data Science
├── Cybersecurity
└── Information Technology
```

The database trigger enforces parent-level hierarchy. The migration uses
`ON CONFLICT DO NOTHING` for repeatable seed execution.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_academic_fields.py
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_migrations.py
cd apps/web
npm run typecheck
npm run lint
npm run test
```

Live PostgreSQL and RLS integration tests remain unavailable in this
environment. SQLite tests cover hierarchy search and owner-scoped preferences;
offline PostgreSQL migration SQL validates the seed and downgrade.
