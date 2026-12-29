# 08 — Deployment Architecture

> **Status:** Phase 1 architecture baseline — draft for approval.
> **Primary reference:** PDF §2 (stack), §10 (deployment), §11 (operations, monitoring), §12 (backups, availability, roadmap), §13 (release). Proposed names/defaults are marked **Proposed**.

## 1. Environments

| Environment | Purpose | Runtime | Data | Who can access |
|---|---|---|---|---|
| **Local development** | Build, debug, test, demo (non-real data only) | `docker compose up` starts web, API, worker, scheduler, PostgreSQL, Redis; files in a local folder | Seeded/synthetic data + fake portal only | Developer |
| **CI** | Lint, type-check, tests, builds, migration and contract checks | GitHub Actions runners with ephemeral Postgres/Redis service containers (proposed) | Test fixtures only; no real portal submissions | Automated |
| **Staging** *(Proposed)* | Pre-release verification, migration rehearsal, extension smoke tests | Same image/roles as production at smaller scale; staging URLs/secrets | Synthetic/test accounts; no real student documents; fake portal | Owner/reviewers with least privilege |
| **Production** | Real single student v1 and later multi-user | One host **or** a managed container platform; TLS proxy; managed PostgreSQL + object storage + managed Redis (or self-managed on private network) | Real student data; encrypted; backups | Student (own data), Admin (operations; no document contents by default), operators |

- No production secrets, real documents, or real portal credentials in local/CI/staging.
- Environment names and domain names are placeholders until approved (see [12 — Risks and open questions](12-risks-and-open-questions.md)).
- **Configuration:** all settings through environment variables validated at application start (fail fast, PDF); `.env.example` lists variable **names** and safe example values only, never real secrets. Runtime secrets come from the platform secret manager.

### 1.1 Configuration surface (proposed names; values per environment)

| Group | Variables (examples) | Notes |
|---|---|---|
| Runtime | `SCHOLAR_ENV`, `SCHOLAR_LOG_LEVEL`, `SCHOLAR_BASE_URL`, `SCHOLAR_WEB_ORIGIN` | Validated enum; strict CORS/Origin. |
| Frontend (public) | `NEXT_PUBLIC_API_BASE_URL` | Public non-secret API origin embedded in the browser bundle; web app appends `/api/v1`. Never place secrets in `NEXT_PUBLIC_*`. |
| Database / Redis | `DATABASE_URL`, `DATABASE_APP_ROLE_URL` (or split user/password), `REDIS_URL` | App role is subject to RLS; separate migration role. |
| Storage | `OBJECT_STORAGE_ENDPOINT`, bucket names, region, credentials reference | Local folder adapter in dev; S3-compatible in production. |
| Auth/session | `SESSION_PEPPER`, `CSRF_SECRET`, `SESSION_IDLE_TTL` | Pepper/secret from secret manager. |
| Extension | `EXTENSION_TOKEN_TTL`, pairing TTL fixed 5 min | Exact token lifetime is an open decision (12). |
| LLM/search | `LLM_PROVIDER` (`deterministic` default, `openai_compatible` supported), `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY` (owner-supplied), `SEARCH_API_KEY` (owner-supplied), per-user/day budgets | PDF A4; keys never logged/returned; production requires HTTPS non-local base URL. |
| Email | Provider, from address, credentials reference | Provider is open (12). |
| Observability | `OTEL_EXPORTER_OTLP_ENDPOINT`, `SENTRY_DSN`, `SENTRY_ENVIRONMENT` | PII scrubbing on. |
| Limits | Upload max bytes, page fetch limits, queue concurrency, rate limits | Defaults from docs 05/07. |

## 2. Production topology

Topology is shown in [03 — System diagrams §9](03-system-diagrams.md#9-deployment-architecture). Summary:

```text
Internet / student browser + extension
        │ HTTPS (443)
        ▼
TLS proxy (managed load balancer / reverse proxy; HSTS, secure headers, request size limits)
        ├── web container(s)      Next.js dashboard
        └── api container(s)      FastAPI /api/v1, health probes
Private network only:
   worker container(s)            Celery workers by queue
   scheduler container            Celery Beat — exactly one replica
   PostgreSQL                     managed, encrypted, PITR, RLS enabled
   Redis                          private, encrypted in transit/at rest where supported
   object storage                 private, versioned, encrypted, S3-compatible
Outbound from workers/API:
   official scholarship sites, search API, LLM provider, email provider, OTel/Sentry
```

- **One monolith codebase, one container image**, started in three roles:
  - `api`: `python -m scholar.main` (or equivalent) serving HTTP behind the proxy.
  - `worker`: `celery -A workers.celery_app worker` with queue routing.
  - `scheduler`: `celery -A workers.celery_app beat` — **exactly one** replica (PDF).
- `web` is a separate Next.js build artifact/container; it is statically/SSR served and calls only the API.
- The **Chrome extension** is not deployed to a server: dev builds load unpacked; production distribution (unpacked/managed policy vs Chrome Web Store) is an open decision (see 12).
- Workers and scheduler never expose inbound HTTP. Only the TLS proxy is public. Database/Redis/object storage are reachable only on the private network with least-privilege credentials.
- API health endpoints: `GET /healthz` (liveness) and `GET /readyz` (checks DB/Redis/config; no secrets) — outside `/api/v1`.

## 3. Local development stack (Docker Compose)

`docker-compose.yml` (Model 01 implemented service names; `files`/object storage remains optional and arrives with the documents model):

| Service | Image/source | Port (host) | Depends on | Purpose |
|---|---|---|---|---|
| `db` | `postgres:16-alpine` | `127.0.0.1:5432` | — | Source of truth; RLS; named volume; init script creates `NOBYPASSRLS` `scholar_app` role; `pg_isready` healthcheck |
| `redis` | `redis:7-alpine` | `127.0.0.1:6379` | — | Celery broker + rate limits; named volume; AOF + `noeviction`; `redis-cli ping` healthcheck |
| `migrate` | `scholarai-backend:local` (same backend image) | — | db (healthy) | One-shot `alembic upgrade head`; app services wait for successful completion |
| `api` | `scholarai-backend:local` | `127.0.0.1:8000` | db, redis, migrate | FastAPI (`python -m scholar.main`); `/healthz` healthcheck |
| `worker` | **same backend image** | — | db, redis, migrate | Celery worker(s) for queues |
| `scheduler` | **same backend image** | — | db, redis, migrate | Celery Beat (single replica) |
| `web` | `apps/web` build (`infrastructure/docker/web.Dockerfile`) | `127.0.0.1:3000` | api (healthy) | Next.js standalone dashboard; build arg `NEXT_PUBLIC_API_BASE_URL` |
| `files` | local folder or MinIO (future/optional) | — | — | Local document/snapshot storage; dev-only credentials |

- All published host ports bind to `127.0.0.1` only; `worker`, `scheduler`, and `migrate` publish none. No source code is bind-mounted; only the PostgreSQL init SQL is mounted read-only.
- `docker compose up --build` brings up the stack from a clean clone after `.env.example` is copied to `.env` with local-only values.
- Static Compose/Dockerfile tests validate services, healthchecks, named volumes, port binding, non-root users, and absence of secrets. Live `docker compose up` requires Docker on the host.
- Seed script creates roles (`student`, `admin`), field taxonomy seed, demo account(s) and synthetic data; no real documents. Not implemented in Model 01.
- The fake portal for extension/e2e tests is a separate test-only service or fixture server, never a real portal.
- Dev credentials are local-only and must be clearly marked non-production.

## 4. Container and process design

- **Image:** multi-stage build; Python version pinned (`python:3.13-slim`); run as non-root user (`UID/GID 10001`); read-only root filesystem where possible; no build tools/secrets in final image; healthcheck; deterministic dependency install from pinned `pyproject.toml` versions. `.dockerignore` excludes `.git`, `.venv`, `.env*`, and local artifacts.
- **Web image:** Next.js production build (`node:20-alpine`, `npm ci` from lockfile, standalone output, non-root `UID/GID 10001`); no server secrets in browser bundles (`NEXT_PUBLIC_*` contains non-secret origins only).
- **Process split:** same image for `api`, `worker`, `scheduler`; command differs; no API/worker code skew.
- **Graceful shutdown:** API drains in-flight requests; Celery workers finish/requeue on `SIGTERM` (`acks_late`, visibility/ack settings) so interrupted tasks resume via lease expiry; scheduler pod replaced only with one replica.
- **Resource limits:** container CPU/memory; parser/OCR steps bounded; Playwright (if enabled for public JS pages) runs only in workers with memory/time limits.
- **Playwright browsers:** baked into the worker image (or a dedicated worker image tag/role) since browser binaries are large; API image need not include them. Same codebase, build-time optional extra — not a separate service.

## 5. CI/CD and release pipeline

```mermaid
flowchart LR
  PR["Pull request"] --> L["Lint, format, type-check"]
  PR --> T["Unit + integration tests (Postgres, Redis)"]
  PR --> C["Contract + generated-types check"]
  PR --> B["Module boundary check (import-linter)"]
  PR --> S["Security: dependency + secret scan"]
  PR --> M["Migration check: empty DB + previous release"]
  L --> G{"All required checks pass?"}
  T --> G
  C --> G
  B --> G
  S --> G
  M --> G
  G -->|"no"| X["Blocked"]
  G -->|"yes"| I["Build images + extension ZIP, SBOM/provenance (proposed)"]
  I --> R["Release: run migrations once (expand phase)"]
  R --> D["Deploy new API/web/worker/scheduler containers"]
  D --> N["Run migrations contract phase later (separate release only when safe)"]
  D --> V["Smoke + readiness checks, monitoring"]
  V --> H["Healthy? keep; else rollback app (DB migrations stay backward-compatible)"]
```

- **CI (GitHub Actions):** lint, types, tests, module boundary check, contract drift check, security scans, build for web/API/extension; migrations tested against an empty database and the previous release (PDF).
- **Release order (PDF):**
  1. Build immutable versioned artifacts/images.
  2. Run Alembic migrations **once** (single release job; not from every API replica) — expand-only changes compatible with the previous app version.
  3. Start/roll new API, worker, scheduler, web containers with the same version.
  4. Run readiness/smoke checks and monitor error/latency signals.
  5. Contract/destructive migration happens in a **later** release after old code is gone (expand → migrate → contract).
- **Zero/low-downtime:** rolling update for API/web/workers; scheduler is recreated as a single instance (brief pause acceptable at v1); tasks are idempotent and resumable so worker turnover is safe.
- **Rollback:** roll back containers/images to the previous release; do **not** roll back schema destructively; forward-fix and contract later. Database restore is a last resort (see §7).
- **Extension release:** versioned ZIP, reviewed permissions/changes, manual Chrome load for dev; store/policy distribution TBD.
- **No automatic release without green required checks**; branch protection proposed on `main`.

## 6. Scaling and availability

| Component | v1 (single user) | Scaling action (PDF) | Constraint |
|---|---|---|---|
| API | 1 replica | Add replicas behind TLS proxy; stateless except DB/Redis/storage | Sessions in DB; CSRF validation stateless with session |
| Web | 1 replica | Add replicas | Static/SSR; no business logic |
| Workers | 1 process (or 1 per queue) | Add workers by queue when backlog grows (PDF); route queues to dedicated worker pools | Tasks idempotent; per-queue concurrency limits |
| Scheduler | **Exactly 1** | Never scale horizontally; leader-lock/replace only on failure | Duplicate Beat would duplicate schedule dispatch; handlers dedupe anyway |
| PostgreSQL | Managed single primary + backups | Scale up/read replica later if justified; PITR | Source of truth; no split DB by default |
| Redis | Managed/single with persistence for queue safety (proposed AOF) | Scale/managed; broker is not source of truth | Job state recoverable from PostgreSQL |
| Object storage | Versioned bucket/prefix | Built-in scale | Private; signed URLs |

- **Availability expectation:** single-host or small managed platform is acceptable for v1 if backups/restore and alerting meet RPO/RTO; no HA SLA claimed until measured (see 12).
- **Degradation:** if Redis is unavailable, API enqueues outbox rows and rejects/defers new async work gracefully; reads remain available; recovery dispatch publishes unsent outbox. If LLM provider/search is down, workflows pause/retry per policy; core profile/documents/application review remains usable. If extension offline, commands wait then expire.
- **Queue backlog:** alert on age/depth; scale worker replicas; failed-job list triage; never duplicate scheduler.

## 7. Backups, disaster recovery, and retention

| Topic | Target / design | Source |
|---|---|---|
| PostgreSQL | Automated daily full + continuous WAL/PITR; encrypted; retention proposed ≥ 14 days PITR + 30-day backups | PDF RPO/RTO |
| Object storage | Versioning + lifecycle; cross-region or separate-bucket copy proposed for production; encrypted | PDF |
| Config/secrets | Infrastructure config in version control (no secrets); secrets backed up/escrowed in secret manager per platform | Proposed |
| **RPO** | **≤ 15 minutes** (PDF) | PDF |
| **RTO** | **≤ 4 hours** (PDF) | PDF |
| Restore drills | Required before launch and periodically (proposed quarterly); measured and recorded | PDF |
| Deleted data | Must leave backups within **30 days**; document the backup lifecycle and deletion-replay procedure | PDF |
| Restore with deletion replay | If restoring a backup taken within 30 days of a deletion, re-apply deletion tombstones/runbook before opening to users | PDF privacy requirement |

**Restore runbook (outline):** declare incident → stop writers/workers → provision/restore PostgreSQL to target PITR timestamp in isolated network → restore object storage versions to matching time → run data-integrity checks + re-apply recent account/document deletions from audit/deletion log → validate RLS and app smoke tests → switch traffic → record RTO/RPO actuals → post-incident review.

## 8. Observability and operations

| Signal | Implementation (PDF) | Key metrics / logs | Alerts (proposed thresholds) |
|---|---|---|---|
| Logs | JSON structured logs; redacted | request id, user pseudonym, module, action, outcome, latency, error class | Error-rate spikes; auth failure spikes |
| Traces | OpenTelemetry spans across API → outbox → task → agent step | Trace context propagated via workflow/task ids | Slow traces / failed spans |
| Errors | Sentry with PII scrubbing | Exception groups, release version | New error type/regression |
| API | Metrics | p50/p95/p99 latency, 4xx/5xx, rate-limit 429s | p95 > 500 ms for CRUD (proposed objective), 5xx > 1% |
| Queues/jobs | Celery + DB task rows | queue depth and age, task duration, retry count, failed jobs, stale leases | Oldest queued task > 5 min; failed jobs > 0 needing triage |
| Sources | Fetch worker logs | source failure rate, fetch latency, quote rejections, conflicts | Repeated official-source failures / verification staleness |
| Cost | Per-call token/cost logs | per-user/day tokens & cost, budget utilization | 80% / 100% budget; abnormal cost growth |
| Security | Audit/event counters | login spikes, authorization failures, revoked-token reuse, origin violations | Spike above baseline; any successful anomalous admin/action |
| Backups | Backup jobs/monitoring | last successful backup, PITR status, restore-drill date | Backup failure/missed schedule |
| Browser/extension | Command/report metrics | command failures, expired commands, unconfirmed submissions, polling errors | Submit unconfirmed; connection problems |

- **Dashboards:** API health, queue/workflow health, source verification health, LLM cost/budgets, security events, browser connection health.
- **Failed-job list:** visible in admin operations (`GET /api/v1/admin/jobs`); retry only eligible system jobs; submit is never retryable (PDF).
- **Runbooks (to be written in `docs/runbooks/` in implementation phases):** deploy, rollback, migration failure, worker stuck, queue backlog, LLM/search outage, source failure spikes, extension token compromise, account compromise, backup/restore, account deletion, secret rotation.

## 9. Operations roles and release checklist

- **Ownership:** v1 owner/operator is also admin; least-privilege admin account exists for review queue/ops; student account is separate.
- **Pre-release checklist (every phase/release):**
  - [ ] Required CI checks green; no skipped security/isolation tests without an explicit, documented waiver.
  - [ ] Migrations expand-only, tested on empty DB and previous release; backup/PITR verified before migrate.
  - [ ] New config variables documented in `.env.example` (names only); fail-fast validation works.
  - [ ] No secrets in diff/logs; dependency/secret scans clean or accepted with rationale.
  - [ ] OpenAPI/shared contracts regenerated; generated TS types match.
  - [ ] Feature behavior + tests for the phase done; previous phase tests still pass.
  - [ ] Monitoring/alerts for new failure modes in place.
  - [ ] Rollback procedure known and tested where relevant.
  - [ ] Demo shown and **explicit go-ahead received** before starting the next phase (brief phase rule).
- **Post-release:** verify health/readiness, smoke-test key journey, watch errors/queues/cost for the release window, record actuals.

## 10. Cost and capacity (v1)

- Fixed costs: TLS proxy/host or managed container platform, managed PostgreSQL, managed Redis, object storage, email provider, error/trace telemetry.
- Variable costs: LLM tokens and web search API calls (owner-supplied keys per PDF A4); capped by per-user/per-day budgets, caching/hashing, and fetch limits.
- No vector database, RAG service, microservice mesh, or dedicated search cluster in v1 (PDF decisions) — intentionally avoids that operational cost.
- **Right-size for one user:** smallest viable managed tiers + backups; add replicas only on measured backlog/latency; review monthly for the first three months.
- Exact provider/pricing choice is an open decision (12); no cost figure is committed in this baseline.
