"""Notifications: dedup, preference gating, read state, and preferences (Model 20)."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.db import Base, get_db_session
from scholar.core.errors import ProblemException
from scholar.modules.identity.infrastructure.models import Role, User, UserRole
from scholar.modules.identity.public import CurrentUser, get_current_user, require_csrf
from scholar.modules.notifications.api.router import router as notifications_router
from scholar.modules.notifications.application.service import NotificationService


def _factory(path: Path) -> tuple[sessionmaker[Session], Engine]:
    import importlib

    importlib.import_module("scholar.modules.identity.infrastructure.models")
    importlib.import_module("scholar.modules.profiles.infrastructure.models")
    importlib.import_module("scholar.modules.documents.infrastructure.models")
    importlib.import_module("scholar.modules.notifications.infrastructure.models")
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, class_=Session), engine


def _user(session: Session, email: str) -> uuid.UUID:
    role = session.scalar(select(Role).where(Role.name == "student"))
    if role is None:
        role = Role(name="student")
        session.add(role)
        session.flush()
    user = User(email=email, password_hash="x", status="active")  # noqa: S106
    session.add(user)
    session.flush()
    session.add(UserRole(user_id=user.id, role_id=role.id))
    session.flush()
    return user.id


def _api(
    tmp_path: Path,
    user_id: uuid.UUID,
    factory: sessionmaker[Session],
    *,
    override_csrf: bool = True,
) -> FastAPI:
    app = FastAPI()
    app.include_router(notifications_router)

    @app.exception_handler(ProblemException)
    async def _problem(request, exc):  # type: ignore[no-untyped-def]
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=exc.status, content={"code": exc.code, "detail": exc.detail}
        )

    def override_session() -> Generator[Session]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=user_id, email="a@example.com", roles=("student",)
    )
    if override_csrf:
        app.dependency_overrides[require_csrf] = lambda: None
    return app


def test_create_deduplicates(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a1.db")
    session = factory()
    user_id = _user(session, "n@example.com")
    session.commit()
    engine.dispose()

    service = NotificationService(session)
    a = service.create(
        user_id=user_id,
        kind="deadline_upcoming",
        ref={"x": 1},
        dedupe_key="d1",
    )
    b = service.create(
        user_id=user_id,
        kind="deadline_upcoming",
        ref={"x": 2},
        dedupe_key="d1",
    )
    assert a is not None and b is not None
    assert a.id == b.id  # same notification, no duplicate
    items, total = service.list(user_id=user_id)
    assert len(items) == 1 and total == 1
    engine.dispose()


def test_preference_gating_suppresses_kind(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a2.db")
    session = factory()
    user_id = _user(session, "n2@example.com")
    # Disable deadline reminders.
    NotificationService(session).update_preferences(
        user_id=user_id, updates={"deadline_reminders": False}
    )
    session.commit()
    engine.dispose()

    service = NotificationService(session)
    result = service.create(
        user_id=user_id,
        kind="deadline_upcoming",
        ref={},
        dedupe_key="d2",
    )
    assert result is None  # suppressed by preference
    engine.dispose()


def test_preference_in_app_off_blocks_all(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a3.db")
    session = factory()
    user_id = _user(session, "n3@example.com")
    NotificationService(session).update_preferences(
        user_id=user_id, updates={"in_app_enabled": False}
    )
    session.commit()
    engine.dispose()

    service = NotificationService(session)
    result = service.create(user_id=user_id, kind="new_match", ref={}, dedupe_key="d3")
    assert result is None
    engine.dispose()


def test_read_state_and_mark_all(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a4.db")
    session = factory()
    user_id = _user(session, "n4@example.com")
    service = NotificationService(session)
    n1 = service.create(user_id=user_id, kind="new_match", ref={}, dedupe_key="m1")
    n2 = service.create(user_id=user_id, kind="new_match", ref={}, dedupe_key="m2")
    assert n1 is not None and n2 is not None
    session.commit()
    engine.dispose()

    service = NotificationService(session)
    service.mark_read(user_id=user_id, notification_id=n1.id)
    session.commit()
    items, total = service.list(user_id=user_id, unread_only=True)
    assert len(items) == 1  # only n2 unread
    assert total == 1
    all_items, all_total = service.list(user_id=user_id)
    assert len(all_items) == 2
    assert all_total == 2
    marked = service.mark_all_read(user_id=user_id)
    assert marked == 1
    engine.dispose()


def test_preferences_update_and_validation(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a5.db")
    session = factory()
    user_id = _user(session, "n5@example.com")
    session.commit()
    engine.dispose()

    service = NotificationService(session)
    prefs = service.update_preferences(
        user_id=user_id, updates={"email_enabled": True, "application_updates": False}
    )
    assert prefs.email_enabled is True
    assert prefs.application_updates is False
    try:
        service.update_preferences(user_id=user_id, updates={"bogus": True})
        raise AssertionError("should have raised")
    except ProblemException:
        pass
    engine.dispose()


def test_api_crud_and_isolation(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "api.db")
    session = factory()
    owner = _user(session, "owner@example.com")
    other = _user(session, "other@example.com")
    session.commit()
    engine.dispose()

    app = _api(tmp_path, owner, factory)
    with TestClient(app) as client:
        # Update a preference via PATCH and verify isolation.
        prefs = client.patch("/notifications/preferences", json={"deadline_reminders": False})
        assert prefs.status_code == 200
        assert prefs.json()["deadline_reminders"] is False

        listed = client.get("/notifications")
        assert listed.status_code == 200
        assert listed.json()["total"] == 0

    # Other user sees their own (empty) list.
    app2 = _api(tmp_path, other, factory)
    with TestClient(app2) as client2:
        listed2 = client2.get("/notifications")
        assert listed2.status_code == 200
        assert listed2.json()["total"] == 0


def test_supported_kinds_align_with_categories(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "kinds.db")
    session = factory()
    user_id = _user(session, "kinds@example.com")
    service = NotificationService(session)
    for kind in ("verification_changes", "expired_opportunity"):
        notification, created = service.create_or_get(
            user_id=user_id, kind=kind, ref={}, dedupe_key=f"kind-{kind}"
        )
        assert notification is not None and created is True
        assert notification.kind == kind
    session.commit()
    engine.dispose()

    app = _api(tmp_path, user_id, factory)
    with TestClient(app) as client:
        listed = client.get("/notifications")
        assert listed.status_code == 200
        assert listed.json()["total"] == 2

    session = factory()
    try:
        NotificationService(session).create(
            user_id=user_id, kind="bogus", ref={}, dedupe_key="bogus"
        )
        raise AssertionError("unknown kind should be rejected")
    except ProblemException as exc:
        assert exc.status == 422
        assert exc.code == "invalid_notification_kind"
    finally:
        session.close()


def test_api_unread_only_total_matches_filtered_count(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "unread.db")
    session = factory()
    user_id = _user(session, "unread@example.com")
    service = NotificationService(session)
    n1 = service.create(user_id=user_id, kind="new_match", ref={}, dedupe_key="u1")
    n2 = service.create(user_id=user_id, kind="new_match", ref={}, dedupe_key="u2")
    assert n1 is not None and n2 is not None
    service.mark_read(user_id=user_id, notification_id=n1.id)
    session.commit()
    engine.dispose()

    app = _api(tmp_path, user_id, factory)
    with TestClient(app) as client:
        unread = client.get("/notifications?unread_only=true")
        assert unread.status_code == 200
        assert unread.json()["total"] == 1
        assert unread.json()["unread"] == 1
        assert len(unread.json()["items"]) == 1
        everything = client.get("/notifications")
        assert everything.status_code == 200
        assert everything.json()["total"] == 2


def test_v1_router_mounts_canonical_notification_and_dashboard_paths() -> None:
    from scholar.api.v1.router import router as v1_router

    app = FastAPI()
    app.include_router(v1_router, prefix="/api/v1")
    paths = set(app.openapi()["paths"])
    assert "/api/v1/notifications" in paths
    assert "/api/v1/notifications/preferences" in paths
    assert "/api/v1/notifications/read-all" in paths
    assert "/api/v1/dashboard/overview" in paths
    assert "/api/v1/dashboard/matches" in paths
    assert "/api/v1/notifications/notifications" not in paths
    assert "/api/v1/dashboard/dashboard/overview" not in paths


def test_mark_read_persists_and_requires_csrf(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "read.db")
    session = factory()
    user_id = _user(session, "read@example.com")
    service = NotificationService(session)
    n1 = service.create(user_id=user_id, kind="new_match", ref={}, dedupe_key="r1")
    n2 = service.create(user_id=user_id, kind="new_match", ref={}, dedupe_key="r2")
    assert n1 is not None and n2 is not None
    n1_id, n2_id = n1.id, n2.id
    session.commit()
    session.close()
    engine.dispose()

    app = _api(tmp_path, user_id, factory)
    with TestClient(app) as client:
        marked = client.post(f"/notifications/{n1_id}/read")
        assert marked.status_code == 200
        assert marked.json()["read_at"] is not None
        listed = client.get("/notifications")
        assert listed.json()["unread"] == 1

        all_read = client.post("/notifications/read-all")
        assert all_read.status_code == 200
        assert all_read.json()["marked_read"] == 1
        listed = client.get("/notifications")
        assert listed.json()["unread"] == 0

    no_csrf_app = _api(tmp_path, user_id, factory, override_csrf=False)
    with TestClient(no_csrf_app) as client:
        assert client.post(f"/notifications/{n2_id}/read").status_code == 401
        assert client.post("/notifications/read-all").status_code == 401
