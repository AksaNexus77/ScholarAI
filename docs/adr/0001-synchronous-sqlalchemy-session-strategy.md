# ADR-0001: Synchronous SQLAlchemy session strategy

- **Status:** Proposed — pending owner approval (implementation foundation in Model 01.3).
- **Date:** 2026-12-26
- **Related:** Issue #8, `docs/architecture/11-architecture-decisions.md` (ADR-009),
  `docs/architecture/04-database-design.md`, `docs/development/BACKEND_SETUP.md`.

## Context

ScholarAI's backend is a FastAPI modular monolith using SQLAlchemy 2.x and
Alembic on PostgreSQL. The foundation must choose a database access model
before any module-owned tables or use cases exist. The choice is hard to
reverse across modules because it shapes dependency signatures, transaction
boundaries, worker task code, and test fixtures.

The architecture baseline deferred the final sync-vs-async decision to Phase 2
and requires a per-PR ADR for hard-to-reverse implementation choices.

## Decision

Use **synchronous SQLAlchemy 2.x** for the foundation:

- A process-wide `Engine` and `sessionmaker[Session]` are created lazily from
  validated settings by `scholar.core.db` (`init_db`, `get_engine`,
  `get_session_factory`, `close_db`) and disposed on application shutdown.
- The API connects with `DATABASE_APP_ROLE_URL` (the RLS-subject application
  role). Alembic connects with `DATABASE_URL` (the migration/owner role).
- FastAPI handlers that need a database session depend on the synchronous
  generator dependency `get_db_session`. FastAPI runs synchronous dependencies
  and handlers in its thread pool. The dependency owns rollback-on-error and
  guaranteed session close, but **not** commits; the application/use-case layer
  owns transaction boundaries and commits explicitly.
- `session_scope` provides the equivalent commit-on-success/rollback-on-error
  context manager for worker tasks and scripts.
- Plain `postgresql://` URLs are normalized to `postgresql+psycopg://` so the
  installed psycopg v3 driver is used consistently by the API and Alembic.
- SQLAlchemy's connection pool uses `pool_pre_ping`, a bounded pool
  (`pool_size=5`, `max_overflow=10`), and a 30-minute recycle interval.

## Alternatives considered

| Alternative | Why not selected now |
|---|---|
| Async SQLAlchemy (`AsyncSession` + asyncpg) throughout | Adds async session lifecycle, greenlet dependencies, and async test plumbing before any module workload exists; FastAPI thread-pool execution is adequate for the initial low-volume foundation. |
| Separate sync engine for Alembic and async engine for the API | Two session conventions across modules and workers; higher maintenance and migration drift risk. |
| Session per request with implicit commit in the dependency | Hides transaction boundaries and makes multi-step use cases and outbox writes harder to reason about; explicit use-case transaction ownership is required by the standards. |
| Raw SQL or another ORM | Rejected by the architecture baseline (ADR-009). |

## Consequences

- Module use cases must call `session.commit()`/`rollback()` (or use
  `session_scope`) at the transaction boundary; handlers must not rely on the
  FastAPI dependency to commit.
- Blocking database queries run in FastAPI's thread pool; long-running or
  high-concurrency workloads will need pool sizing review, and a future async
  migration would require a superseding ADR and module-wide refactor.
- Workers can reuse the same synchronous session helpers and models as the API
  with no version skew.
- Readiness probes use a lightweight synchronous `SELECT 1` against the app
  role engine; database credentials never appear in logs or config reprs.

## Revisit trigger

Revisit when measured API database latency or concurrency shows thread-pool or
connection-pool saturation that synchronous SQLAlchemy cannot meet, or before
a model introduces streaming/long-lived database interactions.
