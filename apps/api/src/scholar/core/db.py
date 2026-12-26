"""Database foundation: SQLAlchemy 2.x engine, session lifecycle, and DI.

Business models belong to modules and import :class:`Base` from here; this
module never defines business tables. The API uses the RLS-subject application
role URL; migrations use the separate owner/migrator URL.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import JSON, DateTime, Engine, MetaData, Uuid, create_engine, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from scholar.core.config import Settings, load_settings

logger = logging.getLogger(__name__)

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base shared by all module-owned SQLAlchemy models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def json_type() -> JSON:
    """Return JSONB on PostgreSQL and portable JSON elsewhere for model tests."""
    return JSON().with_variant(JSONB(), "postgresql")


class UUIDPrimaryKeyMixin:
    """Server-side UUID primary key shared by every table."""

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )


class CreatedAtMixin:
    """UTC creation timestamp."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TimestampMixin(CreatedAtMixin):
    """UTC creation and update timestamps for mutable rows."""

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


def set_current_user(session: Session, user_id: uuid.UUID) -> None:
    """Bind ``app.user_id`` for the current transaction so RLS policies apply.

    The setting is transaction-local (``set_config(..., true)``); callers set it
    inside the transaction that serves the authenticated user's request.
    """
    session.execute(
        text("SELECT set_config('app.user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _to_sqlalchemy_url(raw_url: str) -> str:
    """Select the installed psycopg v3 driver for plain PostgreSQL URLs."""
    if raw_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + raw_url.removeprefix("postgresql://")
    return raw_url


def app_database_url(settings: Settings) -> str:
    """Return the SQLAlchemy URL for the application (RLS-subject) role."""
    return _to_sqlalchemy_url(settings.database_app_role_url.get_secret_value())


def migration_database_url(settings: Settings) -> str:
    """Return the SQLAlchemy URL for the migration/owner role."""
    return _to_sqlalchemy_url(settings.database_url.get_secret_value())


def _create_engine(settings: Settings) -> tuple[Engine, sessionmaker[Session]]:
    engine = create_engine(
        app_database_url(settings),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_recycle=1800,
        connect_args={"connect_timeout": 3},
        echo=False,
    )
    factory = sessionmaker(
        bind=engine,
        class_=Session,
        expire_on_commit=False,
        autoflush=False,
    )
    return engine, factory


def init_db(settings: Settings | None = None) -> tuple[Engine, sessionmaker[Session]]:
    """Create (or replace) the process-wide engine and session factory."""
    global _engine, _session_factory
    close_db()
    resolved = settings if settings is not None else load_settings()
    _engine, _session_factory = _create_engine(resolved)
    return _engine, _session_factory


def get_engine(settings: Settings | None = None) -> Engine:
    """Return the active engine, initializing it lazily when needed."""
    if _engine is None:
        init_db(settings)
    assert _engine is not None  # noqa: S101 - narrowed by init_db
    return _engine


def get_session_factory(settings: Settings | None = None) -> sessionmaker[Session]:
    """Return the active session factory, initializing it lazily when needed."""
    if _session_factory is None:
        init_db(settings)
    assert _session_factory is not None  # noqa: S101 - narrowed by init_db
    return _session_factory


def close_db() -> None:
    """Dispose the engine and clear module state; safe to call repeatedly."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


@contextmanager
def session_scope(settings: Settings | None = None) -> Iterator[Session]:
    """Yield a transactional session: commit on success, roll back on error."""
    session = get_session_factory(settings)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db_session() -> Generator[Session]:
    """FastAPI dependency yielding a request-scoped session.

    Transactions are owned by the application/use-case layer; this dependency
    rolls back on unhandled errors and always closes the session.
    """
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def ping_database(settings: Settings | None = None) -> bool:
    """Return whether PostgreSQL answers ``SELECT 1``; never raises."""
    try:
        with get_engine(settings).connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        logger.warning("readiness.database_unavailable")
        return False
    return True
