# ScholarAI Workers and Infrastructure Setup

> **Status:** Worker and local infrastructure foundation implemented under `workers/`, `infrastructure/`, and root `docker-compose.yml`, now including the scheduled `deadline-reminders` and `discovery-refresh` tasks. Live Redis/Celery/Beat and Docker Compose runtime remain NOT VERIFIED; see [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md).

## 1. Why Celery + Redis + Celery Beat

The architecture baseline ([02 — System architecture](../architecture/02-system-architecture.md), [08 — Deployment architecture](../architecture/08-deployment-architecture.md), and [DEVELOPMENT_STANDARDS.md](DEVELOPMENT_STANDARDS.md)) mandates Celery with Redis as broker and Celery Beat as a single scheduler process. This matches the workload (long-running research/verification/AI tasks, per-queue routing, retries, rate limiting) and the single backend image with three process roles (`api`, `worker`, `scheduler`).

Dramatiq was considered as a lighter alternative but rejected for Model 01 because:

- It would change an approved architecture/standards baseline without a demonstrated limitation requiring an ADR.
- Celery provides built-in Beat scheduling, per-task routing, acks-late/worker-lost handling, soft/hard time limits, and mature Redis transport behavior used by the retry/dead-letter conventions here.
- The application already needs PostgreSQL-backed job/workflow state; Celery is only the transport/execution layer, not the source of truth.

Redis is ephemeral relative to PostgreSQL: the local Compose service enables AOF (`--appendonly yes`) and `noeviction` to reduce queue loss across restarts, while job state remains recoverable from PostgreSQL in later models.

## 2. Prerequisites

| Requirement | Version / note |
|---|---|
| Python | 3.13 (`>=3.13,<3.14`, see `.python-version`) |
| Redis | 7+ (Compose `redis:7-alpine` or local service) |
| PostgreSQL | 16+ (Compose `postgres:16-alpine` or local service) |
| Docker + Docker Compose | Optional for the local container stack |

> **Environment note:** Docker and Docker Compose were not installed in the authoring environment for Model 01. Compose/Dockerfiles are therefore validated by static tests (`tests/infrastructure/`) only; `docker compose config` and live container startup were **not executed** and must be smoke-tested on a machine with Docker before relying on the stack.

## 3. Environment variables

Workers reuse the existing typed settings from `apps/api/src/scholar/core/config.py`; **no new required runtime variables were added**. Root `.env.example` is canonical.

| Variable | Example | Used by |
|---|---|---|
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker + result backend, API readiness |
| `DATABASE_URL` / `DATABASE_APP_ROLE_URL` | see `.env.example` | Migrations/readiness; workers use the app role for future DB work |
| `SCHOLAR_ENV`, `SCHOLAR_LOG_LEVEL`, `SCHOLAR_BASE_URL`, `SCHOLAR_WEB_ORIGIN` | see `.env.example` | Shared settings and logging |
| `SESSION_PEPPER`, `CSRF_SECRET`, `SESSION_IDLE_TTL` | see `.env.example` | Validated at startup; local placeholders only |
| `OBJECT_STORAGE_ENDPOINT`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `SENTRY_ENVIRONMENT`, `SENTRY_DSN`, `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`, `SEARCH_API_KEY`, `EXTENSION_TOKEN_TTL` | see `.env.example` | Validated shared settings (optional values may be empty locally; `LLM_PROVIDER` defaults to `deterministic`) |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` | Web build (public, non-secret) |

Compose-local overrides (optional, purely for local container wiring; defaults are synthetic local-only placeholders):

| Variable | Compose default |
|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `scholar_migrator` / `local-dev-only-not-a-secret` / `scholarai` |
| `POSTGRES_APP_USER` / `POSTGRES_APP_PASSWORD` | `scholar_app` / `local-dev-only-not-a-secret` |
| `NEXT_PUBLIC_API_BASE_URL` build arg | `http://localhost:8000` |

Startup fails fast with secret-free `ConfigurationError` messages on missing or malformed values.

## 4. Local stack with Docker Compose

```powershell
# From the repository root
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
```

Services in root `docker-compose.yml`:

| Service | Image | Host port | Notes |
|---|---|---|---|
| `db` | `postgres:16-alpine` | `127.0.0.1:5432` | Named volume `pgdata`; init script creates `scholar_app` with `NOBYPASSRLS`; `pg_isready` healthcheck |
| `redis` | `redis:7-alpine` | `127.0.0.1:6379` | Named volume `redisdata`; AOF + `noeviction`; `redis-cli ping` healthcheck |
| `migrate` | `scholarai-backend:local` | none | One-shot `alembic upgrade head`; completes before app roles start |
| `api` | `scholarai-backend:local` | `127.0.0.1:8000` | `python -m scholar.main`; `/healthz` container healthcheck |
| `worker` | `scholarai-backend:local` | none | `celery -A workers.celery_app worker --loglevel=info --concurrency=2` |
| `scheduler` | `scholarai-backend:local` | none | `celery -A workers.celery_app beat --loglevel=info --schedule /tmp/celerybeat-schedule`; exactly one replica |
| `web` | `scholarai-web:local` | `127.0.0.1:3000` | Next.js standalone production server built with `NEXT_PUBLIC_API_BASE_URL` |

- All published ports bind to `127.0.0.1` only. Workers and scheduler expose no ports.
- No source code is bind-mounted into containers; only the PostgreSQL init SQL is mounted read-only.
- `migrate`, `api`, `worker`, and `scheduler` use the same backend image so code cannot skew.
- Images are multi-stage, pinned, and run as non-root UID/GID `10001`. `.dockerignore` keeps `.git`, `.venv`, `.env*`, and frontend build artifacts out of build contexts.
- Health checks:

```powershell
docker compose ps
docker compose exec api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/readyz').read().decode())"
docker compose exec redis redis-cli ping
docker compose logs -f worker scheduler
docker compose down
```

`docker compose down -v` also deletes local `pgdata`/`redisdata` volumes and is only for resetting local development state.

## 5. Running without Docker

1. Start local PostgreSQL 16 and Redis 7, create the database/roles matching `.env` (the Compose init SQL at `infrastructure/docker/postgres/init-app-role.sql` is the reference for the `NOBYPASSRLS` app role), and copy `.env.example` to `.env`.
2. Install the backend/worker environment: see [BACKEND_SETUP.md](BACKEND_SETUP.md).
3. Run migrations once:

```powershell
.\.venv\Scripts\python.exe -m alembic -c apps/api/alembic.ini upgrade head
```

4. Start the API, worker, scheduler, and web in separate terminals:

```powershell
.\.venv\Scripts\python.exe -m scholar.main
.\.venv\Scripts\celery.exe -A workers.celery_app worker --loglevel=info
.\.venv\Scripts\celery.exe -A workers.celery_app beat --loglevel=info --schedule .celerybeat-schedule
cd apps/web; npm run dev
```

On Windows, `--pool=solo` (or `--pool=threads`) may be needed for local worker debugging; Linux containers use the default prefork pool.

## 6. Worker architecture and task conventions

Entry point: `workers/celery_app.py` exposes `celery_app` built by `create_celery_app()` from validated settings. CLI resolution was verified with `python -m celery -A workers.celery_app report`.

Queues (all seven configured; task routes map `workers.tasks.<domain>.*` to each queue):

| Queue | Task module prefix |
|---|---|
| `research` | `workers.tasks.research.*` |
| `verification` | `workers.tasks.verification.*` |
| `documents` | `workers.tasks.documents.*` |
| `assessment` | `workers.tasks.assessment.*` |
| `ai` | `workers.tasks.ai.*` |
| `notifications` | `workers.tasks.notifications.*` |
| `maintenance` (default) | `workers.tasks.maintenance.*`, `workers.tasks.system.ping` |

- **Registered tasks:** `workers.tasks.system.ping` (smoke/health task), `workers.tasks.notifications.*` (deadline reminders with idempotent created/deduplicated/suppressed results), and `workers.tasks.research.*` (controlled fixture discovery sweep; no scraping). No submit-class task is registered; application submission is never auto-retried.
- **Job envelope** (`workers/envelope.py`): versioned JSON object (`schema_version=1`) with `workflow_id`, `task_id`, `idempotency_key`, optional `user_id`, and `input`; extra fields rejected. Tasks must be safe to redeliver and dedupe using `idempotency_key`.
- **Base task** (`workers/base.py`, `ScholarTask`): validates the envelope, binds request ID to `task_id`, emits JSON lifecycle logs (`task.started`, `task.succeeded`, `task.retry_scheduled`, `task.dead_lettered`) with redaction.
- **Retry policy:** only `TransientTaskError` is retried, bounded to 3 retries with exponential backoff (2s, 4s, 8s) plus jitter, capped at 60s. Permanent (`PermanentTaskError`) and unexpected non-transient errors fail fast. Exhausted and fail-fast errors are logged as structured dead-letter events with reason, error class, IDs, and no payload/secrets.
- **Submit safety:** any task-name segment equal to `submit`, starting with `submit_`, or ending with `_submit` is submit-class and is **never retried**, even on transient-looking errors.
- **Delivery settings:** `task_acks_late=True`, `task_reject_on_worker_lost=True`, `worker_prefetch_multiplier=1`, `task_time_limit=600`, `task_soft_time_limit=540`, JSON-only serializer/accept content, UTC, Redis visibility timeout 3600s.
- **Scheduler:** `workers/schedules.py` defines two daily Beat jobs: `deadline-reminders` (`notifications` queue) and `discovery-refresh` (`research` queue). The scheduler must run as a single replica. Live Beat execution is not verified in this environment.
- **Graceful shutdown:** `worker_shutdown` signal logs `worker.shutdown` and disposes pooled SQLAlchemy connections via `close_db()`. Ack-late + reject-on-worker-lost requeues interrupted tasks.

To drain specific queues with dedicated workers, pass `-Q`:

```powershell
.\.venv\Scripts\celery.exe -A workers.celery_app worker --loglevel=info -Q ai,research
```

## 7. Health checks and verification

| Endpoint / check | Expected |
|---|---|
| `GET http://127.0.0.1:8000/healthz` | `200 {"status":"healthy"}` (liveness, no dependency I/O) |
| `GET http://127.0.0.1:8000/readyz` | `200 {"status":"ready","checks":{"postgres":"ok","redis":"ok"}}`; `503` if PostgreSQL or Redis is unavailable |
| `GET http://127.0.0.1:8000/api/v1/health` | Versioned health probe |
| `celery -A workers.celery_app report` | Prints Celery config with broker/result passwords masked |
| `pytest -q` | Runs backend, worker, and infrastructure static tests |

## 8. Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| API/worker exits on startup with `ConfigurationError` | Missing/invalid documented env variable; copy `.env.example` to `.env` or provide Compose environment. Errors list variable names only, never secret values. |
| `readyz` returns 503 | PostgreSQL or Redis not running/reachable, or `DATABASE_URL`/`DATABASE_APP_ROLE_URL`/`REDIS_URL` host mismatch inside Compose (`db`/`redis` hostnames are injected for containers). |
| Worker starts but processes no tasks | Task routed to a different queue; check route table and inspect `docker compose logs worker`. Dedicated workers must include the queue via `-Q`. |
| Migration fails/permission denied | Connect with `DATABASE_URL` (owner/migrator role); the `scholar_app` role is intentionally `NOBYPASSRLS` and limited for runtime access. |
| Port already in use | Local PostgreSQL (5432), Redis (6379), API (8000), or web (3000) already running; stop the conflicting service or override the host port mapping locally. |
| Duplicate scheduled jobs | More than one `scheduler` instance is running; keep exactly one Celery Beat replica. |

## 9. Known limitations

- Docker/Compose runtime validation is blocked in the authoring environment (Docker not installed); only static YAML/Dockerfile tests were executed.
- Local Redis has no password/TLS and local Compose uses synthetic placeholder credentials; production requires `rediss://`, secret-manager credentials, and private networking.
- Documents use the local folder adapter rooted at `OBJECT_STORAGE_ROOT`; external S3-compatible object storage is reserved via `OBJECT_STORAGE_ENDPOINT` and is not verified, and no `files` Compose service is defined yet.
- The Beat schedule has `deadline-reminders` and `discovery-refresh`, but live worker/Beat execution against Redis/PostgreSQL has not been run. Playwright/browser binaries are not baked into the worker image.
- CI workflow exists (`.github/workflows/ci.yml`) and was green on prior code commit `6469602` (run `52671689275`); fixes `e2a83c1..57d93be` and docs `ee1e48f` passed CI (runs `52990332068` / `52991606678`), final follow-up fixes `5943620`, `0ca4cf9` plus docs `cc0d691` passed run `52996922535`, and docs `896e787` passed run `52997345414` (both latest runs: all five jobs). Edits after `896e787` are not yet CI-confirmed. Local worker tests: **44 passed**; in-process registration validated 3 tasks, 7 queue routes, 8 route entries, and Beat jobs `deadline-reminders` + `discovery-refresh`. Local checks cover SQLite/in-process behavior only.

## 10. References

- [08 — Deployment architecture](../architecture/08-deployment-architecture.md)
- [07 — Security and privacy](../architecture/07-security-and-privacy.md)
- [BACKEND_SETUP.md](BACKEND_SETUP.md), [FRONTEND_SETUP.md](FRONTEND_SETUP.md)
- [DEVELOPMENT_STANDARDS.md](DEVELOPMENT_STANDARDS.md)
