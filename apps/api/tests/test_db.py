"""Tests for SQLAlchemy engine/session lifecycle, dependency, and probes."""

from __future__ import annotations

import uuid
from typing import Any, cast
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.config import Settings
from scholar.core.db import (
    app_database_url,
    close_db,
    get_db_session,
    get_engine,
    get_session_factory,
    init_db,
    migration_database_url,
    ping_database,
    session_scope,
    set_current_user,
)


def test_database_urls_select_roles_and_psycopg_driver(settings: Settings) -> None:
    app_url = app_database_url(settings)
    migration_url = migration_database_url(settings)
    assert app_url.startswith("postgresql+psycopg://scholar_app:")
    assert migration_url.startswith("postgresql+psycopg://scholar_migrator:")
    explicit = settings.model_copy(
        update={
            "database_app_role_url": SecretStr(
                "postgresql+psycopg://scholar_app:pw@localhost:5432/scholarai"
            )
        }
    )
    assert app_database_url(explicit) == (
        "postgresql+psycopg://scholar_app:pw@localhost:5432/scholarai"
    )


def test_init_db_uses_application_role_engine(settings: Settings) -> None:
    engine, factory = init_db(settings)
    try:
        assert engine.dialect.name == "postgresql"
        assert engine.dialect.driver == "psycopg"
        rendered = engine.url.render_as_string(hide_password=False)
        assert "scholar_app" in rendered
        assert "scholar_migrator" not in rendered
        assert engine.echo is False
        session = factory()
        try:
            assert isinstance(session, Session)
            assert session.is_active
        finally:
            session.close()
    finally:
        close_db()


def test_engine_and_factory_initialize_lazily_and_close_idempotently(
    settings: Settings,
) -> None:
    close_db()
    first_engine = get_engine(settings)
    first_factory = get_session_factory()
    assert get_engine() is first_engine
    assert get_session_factory() is first_factory
    close_db()
    close_db()
    second_engine = get_engine(settings)
    assert second_engine is not first_engine
    close_db()


def _sqlite_session_factory() -> tuple[Engine, sessionmaker[Session]]:
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE items (id INTEGER PRIMARY KEY)"))
    return engine, sessionmaker(bind=engine, class_=Session)


def test_session_scope_commits_on_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, factory = _sqlite_session_factory()

    def fake_get_session_factory(settings: Settings | None = None) -> sessionmaker[Session]:
        return factory

    monkeypatch.setattr("scholar.core.db.get_session_factory", fake_get_session_factory)
    with session_scope() as session:
        session.execute(text("INSERT INTO items (id) VALUES (1)"))
    with engine.connect() as connection:
        count = connection.execute(text("SELECT COUNT(*) FROM items")).scalar_one()
    assert count == 1
    engine.dispose()


def test_session_scope_rolls_back_on_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, factory = _sqlite_session_factory()

    def fake_get_session_factory(settings: Settings | None = None) -> sessionmaker[Session]:
        return factory

    monkeypatch.setattr("scholar.core.db.get_session_factory", fake_get_session_factory)
    with pytest.raises(RuntimeError, match="boom"), session_scope() as session:
        session.execute(text("INSERT INTO items (id) VALUES (2)"))
        raise RuntimeError("boom")
    with engine.connect() as connection:
        count = connection.execute(text("SELECT COUNT(*) FROM items")).scalar_one()
    assert count == 0
    engine.dispose()


def test_session_scope_control_flow_calls_commit_rollback_and_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = MagicMock(spec=Session)
    factory = MagicMock(return_value=session)

    def fake_get_session_factory(settings: Settings | None = None) -> MagicMock:
        return factory

    monkeypatch.setattr("scholar.core.db.get_session_factory", fake_get_session_factory)
    with session_scope():
        pass
    session.commit.assert_called_once()
    session.rollback.assert_not_called()
    session.close.assert_called_once()
    session.reset_mock()

    with pytest.raises(RuntimeError, match="fail"), session_scope():
        raise RuntimeError("fail")
    session.commit.assert_not_called()
    session.rollback.assert_called_once()
    session.close.assert_called_once()


def test_get_db_session_yields_and_closes_on_normal_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = MagicMock(spec=Session)
    factory = MagicMock(return_value=session)

    def fake_get_session_factory(settings: Settings | None = None) -> MagicMock:
        return factory

    monkeypatch.setattr("scholar.core.db.get_session_factory", fake_get_session_factory)
    generator = get_db_session()
    assert next(generator) is session
    generator.close()
    session.rollback.assert_not_called()
    session.commit.assert_not_called()
    session.close.assert_called_once()


def test_get_db_session_rolls_back_and_closes_on_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = MagicMock(spec=Session)
    factory = MagicMock(return_value=session)

    def fake_get_session_factory(settings: Settings | None = None) -> MagicMock:
        return factory

    monkeypatch.setattr("scholar.core.db.get_session_factory", fake_get_session_factory)
    generator = get_db_session()
    assert next(generator) is session
    with pytest.raises(RuntimeError, match="handler failed"):
        generator.throw(RuntimeError("handler failed"))
    session.rollback.assert_called_once()
    session.close.assert_called_once()


def test_ping_database_returns_true_for_sqlite_probe(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    engine = create_engine("sqlite://")

    def fake_get_engine(settings: Settings | None = None) -> Engine:
        return engine

    monkeypatch.setattr("scholar.core.db.get_engine", fake_get_engine)
    assert ping_database(settings) is True
    engine.dispose()


def test_ping_database_fails_closed_on_connection_error(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    def failing_get_engine(settings: Settings | None = None) -> Engine:
        raise ConnectionError("database down")

    monkeypatch.setattr("scholar.core.db.get_engine", failing_get_engine)
    assert ping_database(settings) is False


def test_ping_database_fails_closed_on_query_error(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    connection = MagicMock()

    def failing_execute(statement: Any) -> None:
        raise RuntimeError("query rejected")

    connection.execute.side_effect = failing_execute
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value = connection

    def fake_get_engine(settings: Settings | None = None) -> Engine:
        return cast(Engine, engine)

    monkeypatch.setattr("scholar.core.db.get_engine", fake_get_engine)
    assert ping_database(settings) is False


def test_set_current_user_uses_transaction_local_setting() -> None:
    session = MagicMock(spec=Session)
    user_id = uuid.uuid4()

    set_current_user(session, user_id)

    statement, params = session.execute.call_args.args
    assert "set_config('app.user_id'" in str(statement)
    assert params == {"user_id": str(user_id)}
