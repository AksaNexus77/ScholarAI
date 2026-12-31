# ScholarAI Database Setup

This guide covers the database schema and setup. The authoritative schema
baseline is [04 - Database Design](../architecture/04-database-design.md).

## Architecture

- PostgreSQL 16 is the source of truth.
- SQLAlchemy 2.x owns typed ORM metadata and synchronous sessions.
- Alembic owns one linear migration history.
- Each module owns its tables under `apps/api/src/scholar/modules/<module>/infrastructure/`.
- The migration role creates schema. The application role only runs application
  queries and is created with `NOBYPASSRLS`.
- The application sets `app.user_id` transaction-locally with `set_current_user()`.
- Repositories and services must still filter by `user_id`; RLS is defense in depth.

The initial migration created 38 tables across 10 table-owning modules; later
models bring the current schema to **44 tables** at migration head **0015**
(`verification_reviews`, `notification_preferences`, discovery provenance and
`discovery_ingestion_failures` were added). The `admin` module owns no tables.

## Local setup

1. Copy `.env.example` to `.env` and replace local-development placeholders.
2. Start PostgreSQL:

   ```powershell
   docker compose up -d postgres
   ```

3. Apply migrations with the migration role:

   ```powershell
   cd apps/api
   ..\..\.venv\Scripts\alembic.exe upgrade head
   ```

The migration role URL is `DATABASE_URL`; the application role URL is
`DATABASE_APP_ROLE_URL`. Never log or commit either URL's credentials.

## Schema overview

| Area | Tables |
|---|---|
| Identity | `users`, `roles`, `user_roles`, `user_sessions`, `one_time_tokens` |
| Profiles and fields | `student_profiles`, `academic_records`, `language_qualifications`, `skills`, `experiences`, `academic_fields`, `preferred_fields` |
| Documents | `student_documents`, `document_versions` |
| Scholarship catalogue and verification | `scholarships`, `scholarship_cycles`, `scholarship_sources`, `scholarship_claims`, `scholarship_fields`, `scholarship_requirements`, `scholarship_funding`, `portal_policies`, `verification_reviews` |
| Discovery | `official_sources`, `discovery_runs`, `discovery_candidates`, `discovery_ingestion_failures` |
| Assessment | `eligibility_assessments`, `scholarship_matches` |
| Applications | `applications`, `application_versions`, `application_fields`, `application_documents`, `application_approvals`, `submission_records` |
| Browser | `browser_connections`, `browser_commands` |
| Notifications | `notifications`, `notification_preferences` |
| AI state | `agent_workflows`, `agent_tasks`, `agent_logs` |
| Audit and outbox | `audit_logs`, `outbox` |

Key invariants:

- UUID primary keys and `timestamptz` timestamps.
- Exact `numeric` values for funding and cost.
- Composite ownership keys for child rows such as application versions,
  application fields/documents, approvals, submission records, and browser commands.
- Case-insensitive email uniqueness and partial unique indexes for preferences.
- Immutable application versions, fields, documents, agent logs, and audit logs.
- Approval transition trigger; live approval partial unique index; 24-hour expiry check.
- Academic-field hierarchy trigger and document-version ownership.

## Entity relationship summary

```mermaid
erDiagram
  users ||--o{ student_profiles : owns
  users ||--o{ applications : creates
  scholarships ||--o{ scholarship_cycles : has
  scholarship_cycles ||--o{ eligibility_assessments : receives
  eligibility_assessments ||--o| scholarship_matches : ranks
  applications ||--o{ application_versions : snapshots
  application_versions ||--o{ application_fields : contains
  application_versions ||--o{ application_documents : attaches
  application_versions ||--o{ application_approvals : approves
  application_approvals ||--o| submission_records : confirms
  student_documents ||--o{ document_versions : versions
  application_documents }o--|| document_versions : binds
```

## RLS and role boundaries

The initial migration enables RLS and creates `FOR ALL` owner policies on all
26 user-owned tables. `users` compares `id`; all other owner tables compare
`user_id` to `current_setting('app.user_id', true)::uuid`.

The application role is created with `NOBYPASSRLS`. The migration role is
separate and owns schema. `audit_logs` is append-only for the application role:
the migration revokes `UPDATE` and `DELETE`.

This is not a complete authorization implementation. A live PostgreSQL
integration suite must prove two-user isolation and verify that unset or
incorrect `app.user_id` contexts return no rows. Repository predicates remain
required.

## Migration commands

Run from repository root:

```powershell
.\.venv\Scripts\alembic.exe -c apps/api/alembic.ini heads
.\.venv\Scripts\alembic.exe -c apps/api/alembic.ini history
.\.venv\Scripts\alembic.exe -c apps/api/alembic.ini upgrade head --sql
.\.venv\Scripts\alembic.exe -c apps/api/alembic.ini downgrade 0001:base --sql
```

For a live database:

```powershell
.\.venv\Scripts\alembic.exe -c apps/api/alembic.ini upgrade head
.\.venv\Scripts\alembic.exe -c apps/api/alembic.ini downgrade 0001:base
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_db.py
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_database_schema.py
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_migrations.py
```

Tests use SQLite for metadata creation and Alembic offline SQL. They do not
connect to production or development PostgreSQL.

## Backup and recovery

- Use encrypted PostgreSQL backups and point-in-time recovery in production.
- Test restore procedures before release.
- Account deletion must purge personal rows and files while retaining
  pseudonymous audit rows.
- A restored backup may contain deleted personal data; reapply deletion records
  within the documented backup retention window.

## Limitations and unresolved decisions

- Docker, `psql`, and a live PostgreSQL server were unavailable in this
  environment, so live schema/RLS integration tests were not run.
- Alembic head is **0015** with **44 metadata tables**; offline SQL generation
  and SQLite metadata tests pass locally. Live PostgreSQL verification (RLS,
  roles/permissions, JSONB) remains NOT VERIFIED.
- Module repositories, services, API routes, workers, and frontend features are
  implemented and covered by local SQLite/in-process tests (full suite 267
  passed; 8 migration/schema tests passed); they are not PostgreSQL-runtime
  verified here. The final follow-up fixes changed backend code/tests only and
  required no migration or schema changes (head remains `0015`).
- Exact extension-token lifetime and production role naming remain open
  deployment decisions.
