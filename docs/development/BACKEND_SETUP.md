# ScholarAI Backend Setup

> **Status:** Models 01–22 are implemented on `develop` (migration head `0015`, 44 metadata tables). This guide covers the shared backend package under `apps/api/`; see [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md) for audit evidence and runtime gaps.

## 1. Prerequisites

| Requirement | Version / note |
|---|---|
| Python | 3.13 (`>=3.13,<3.14`, see `.python-version`) |
| PostgreSQL | Local service or the Compose stack (`docs/development/WORKER_AND_INFRASTRUCTURE_SETUP.md`) |
| Redis | Local service or the Compose stack; required for `/readyz` and workers |
| Git | For cloning and branch workflow |

Run all commands below from the repository root unless noted otherwise.

## 2. Install and configure

### 2.1 Create the virtual environment and install the project

```powershell
python -m venv .venv
. .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

The project metadata lives in the root `pyproject.toml`. It installs the
`scholar` package, the `scholar-api` entry point, and the `[dev]` tooling
(pytest, coverage, Ruff, mypy, import-linter).

### 2.2 Environment file

```powershell
Copy-Item .env.example .env
```

`apps/api/src/scholar/core/config.py` loads only the variables documented in
`.env.example`; unknown variables are ignored. Validation fails fast at startup
with a secret-free `ConfigurationError`. `SecretStr` fields are masked in
representations, and logs are redacted by `scholar.core.logging`.

| Variable | Purpose |
|---|---|
| `SCHOLAR_ENV` | `local`, `ci`, `staging`, or `production` |
| `SCHOLAR_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL` |
| `SCHOLAR_BASE_URL` | API base URL; supplies the trusted host and default port |
| `SCHOLAR_WEB_ORIGIN` | The only allowed CORS origin |
| `DATABASE_URL` | Migration/owner-role PostgreSQL URL used by Alembic |
| `DATABASE_APP_ROLE_URL` | RLS-subject application-role URL used by the API engine and sessions |
| `REDIS_URL` | Redis URL used by readiness probes and workers |
| `OBJECT_STORAGE_ENDPOINT` | Object-storage endpoint |
| `SESSION_PEPPER`, `CSRF_SECRET` | 32+ character secrets (local placeholders only) |
| `SESSION_IDLE_TTL` | Session idle TTL such as `12h`, `30m`, or `45s` |
| `EXTENSION_TOKEN_TTL` | Optional extension-token lifetime |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`, `SEARCH_API_KEY` | Optional; provider defaults to `deterministic`, `openai_compatible` requires model, base URL, and key (HTTPS/non-local in production) |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Optional OTLP endpoint |
| `SENTRY_DSN`, `SENTRY_ENVIRONMENT` | Optional Sentry DSN and required environment tag |

`DATABASE_URL` and `DATABASE_APP_ROLE_URL` must target the same host, port, and
database name with different roles. Plain `postgresql://` URLs are normalized
to the installed psycopg v3 driver internally; no credentials are written to
`alembic.ini`.

Production safety gates reject DEBUG logging, non-HTTPS public URLs,
non-`rediss://` Redis URLs, local hostnames, local/placeholder secrets, and a
`SENTRY_ENVIRONMENT` of `local`.

## 3. Database and migrations

### 3.1 Local database roles

Example bootstrap SQL for local development (synthetic credentials only):

```sql
CREATE ROLE scholar_migrator LOGIN PASSWORD 'local-dev-only-not-a-secret';
CREATE ROLE scholar_app LOGIN PASSWORD 'local-dev-only-not-a-secret' NOINHERIT;
CREATE DATABASE scholarai OWNER scholar_migrator;
GRANT CONNECT ON DATABASE scholarai TO scholar_app;
```

### 3.2 Alembic

Configuration lives at `apps/api/alembic.ini`; the environment script and
migration templates live under `apps/api/migrations/`. The environment reads
validated settings through `load_settings()` and uses the migration-role
`DATABASE_URL`. Migrations reach head `0015` (44 metadata tables).

```powershell
# Apply all migrations to head
.venv\Scripts\alembic.exe -c apps/api/alembic.ini upgrade head

# Other commands
.venv\Scripts\alembic.exe -c apps/api/alembic.ini heads
.venv\Scripts\alembic.exe -c apps/api/alembic.ini history
.venv\Scripts\alembic.exe -c apps/api/alembic.ini revision --autogenerate -m "describe change"
.venv\Scripts\alembic.exe -c apps/api/alembic.ini downgrade -1
```

Future model modules register metadata on `scholar.core.db.Base`; they are
already imported by `apps/api/migrations/env.py` for discovery.

## 4. Run the API

```powershell
# Factory entry point (recommended for development)
.venv\Scripts\uvicorn.exe scholar.main:create_app --factory --host 127.0.0.1 --port 8000 --reload

# Or the installed console script
.venv\Scripts\scholar-api.exe
```

The app factory configures JSON logging, trusted-host and CORS middleware,
request correlation, exception handling, `/healthz` and `/readyz`, and mounts
the versioned router under `/api/v1`. The lifespan creates the SQLAlchemy
engine/session factory for the application role on startup and disposes it on
shutdown.

| Endpoint | Purpose |
|---|---|
| `GET /healthz` | Process liveness; returns `200 {"status":"healthy"}` |
| `GET /readyz` | Readiness; pings PostgreSQL and Redis; `200` ready or `503` not ready |
| `GET /api/v1/health` | Versioned router liveness check |
| `GET /api/v1/docs` | Swagger UI |
| `GET /api/v1/redoc` | ReDoc |
| `GET /api/v1/openapi.json` | OpenAPI schema |

## 5. Error handling, logging, and database sessions

- Errors use RFC 7807 `application/problem+json` with `type`, `title`,
  `status`, `detail`, `instance`, and stable `code`; validation errors add an
  `errors` list with `field`, `code`, and `message`.
- Unexpected errors return a safe `500 internal_error` message containing the
  request ID, never a stack trace or secret. Logs include the exception with
  redacted fields.
- `X-Request-Id` is accepted when it matches `[A-Za-z0-9][A-Za-z0-9._-]{0,127}`;
  otherwise a UUID is generated. The ID is returned on every response and
  bound to structured log records.
- Logs are single-line JSON with `timestamp`, `level`, `service`, `logger`,
  `event`, `request_id`, and redacted extra fields/exceptions.
- `scholar.core.db` exports `Base`, `init_db`, `close_db`, `get_engine`,
  `get_session_factory`, `get_db_session`, `session_scope`, and `ping_database`.
  `get_db_session` is the FastAPI request-scoped generator dependency: it
  rolls back on exceptions and always closes; use cases own commits. See
  `docs/adr/0001-synchronous-sqlalchemy-session-strategy.md`.

## 6. Tests and quality checks

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m pytest --cov=scholar --cov-report=term-missing apps/api/tests
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m ruff format --check .
.venv\Scripts\python.exe -m mypy
.venv\Scripts\lint-imports.exe
.venv\Scripts\python.exe -m pip check
```

Test coverage includes configuration validation and secret masking, app
startup/entry point, health/readiness success and failure, CORS and trusted
hosts, RFC 7807 errors (404/405/409/422/500), request correlation, JSON
logging/redaction, SQLAlchemy engine/session lifecycle, Alembic discovery, and
all domain/worker/extension/deployment suites. Full local suite: **267 passed**
(SQLite/in-process ASGI; worker suite **44 passed**; see the final acceptance
report). Changed backend files pass `ruff format --check`; the repo-wide check
still flags 16 pre-existing untouched files.

## 7. Known limitations

- Authentication routes, server-side sessions, CSRF enforcement, password
  reset, verification, roles, account deletion, owner-scoped profile
  management, academic-field search, preference replacement, and owner-scoped
  academic-record CRUD, professional experience/skill CRUD, and language
  qualification CRUD are implemented under `identity` and `profiles`.
- Secure private document upload, versioning, soft deletion, and signed
  download URLs are implemented under `documents`.
- Profile completion and discovery readiness are derived from persisted
  profile, academic, professional, language, and document data.
- All models 01–22 are implemented on `develop` through migration `0015`;
  see `docs/development/FINAL_ACCEPTANCE_REPORT.md` for the audit status and
  runtime-verification gaps (PostgreSQL/Redis/Docker/Celery live runtime not
  verified locally).
- `/readyz` requires live PostgreSQL and Redis services; it returns `503`
  when either is unreachable.
- Synchronous SQLAlchemy is an intentional foundation choice; revisit via a
  new ADR if measured load requires async database access.
- Local `.env.example` secrets are synthetic placeholders; never reuse them
  outside local development.

## 8. References

- `docs/architecture/05-api-design.md` — API conventions and problem codes.
- `docs/architecture/07-security-and-privacy.md` — security and logging rules.
- `docs/architecture/08-deployment-architecture.md` — runtime roles and probes.
- `docs/development/DEVELOPMENT_STANDARDS.md` — coding, testing, and workflow standards.
- `docs/adr/0001-synchronous-sqlalchemy-session-strategy.md` — session strategy ADR.
