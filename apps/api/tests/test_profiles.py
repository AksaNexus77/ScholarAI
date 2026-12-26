"""Student profile persistence, service, and API tests."""

from __future__ import annotations

import importlib
import uuid
from collections.abc import Generator
from datetime import date
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.db import Base, get_db_session
from scholar.modules.identity.public import (
    CurrentUser,
    get_current_user,
    require_csrf,
)
from scholar.modules.profiles.api.router import router as profiles_router
from scholar.modules.profiles.application.service import ProfileService
from scholar.modules.profiles.infrastructure.repository import ProfileRepository


def _session_factory(path: Path) -> tuple[sessionmaker[Session], Engine]:
    importlib.import_module("scholar.modules.documents.infrastructure.models")
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, class_=Session)
    return factory, engine


def _profile_values() -> dict[str, object]:
    return {
        "name": "A. Student",
        "nationality": "British",
        "country": "United Kingdom",
        "contact": {"email": "student@example.com", "preferred_method": "email"},
        "dob": date(2000, 1, 2),
        "address": "10 Example Street",
        "educational_goals": "Climate adaptation",
        "privacy_settings": {
            "profile_visible": True,
            "show_contact": False,
            "show_dob": False,
            "show_nationality": True,
        },
    }


def test_profile_create_get_update_and_completion(tmp_path: Path) -> None:
    factory, engine = _session_factory(tmp_path / "profile.db")
    service = ProfileService(ProfileRepository())
    user_id = uuid.uuid4()
    session = factory()

    created = service.create(
        session,
        user_id=user_id,
        values=_profile_values(),
    )
    session.commit()
    loaded = service.get(session, user_id=user_id)
    updated = service.update(
        session,
        user_id=user_id,
        changes={"country": "Canada", "educational_goals": "AI policy"},
    )
    session.commit()

    assert created.user_id == user_id
    assert loaded.name == "A. Student"
    assert updated.country == "Canada"
    assert updated.educational_goals == "AI policy"
    assert updated.completion.percentage == 100
    assert updated.completion.complete
    assert updated.completion.optional_missing_fields == ()
    session.close()
    engine.dispose()


def test_profile_repository_filters_by_owner(tmp_path: Path) -> None:
    factory, engine = _session_factory(tmp_path / "ownership.db")
    repository = ProfileRepository()
    owner_a = uuid.uuid4()
    owner_b = uuid.uuid4()
    session = factory()
    repository.create(
        session,
        user_id=owner_a,
        name="Owner A",
        nationality=None,
        residence=None,
        contact=None,
        dob=None,
        address=None,
        research_interests=None,
        privacy_settings={},
    )
    repository.create(
        session,
        user_id=owner_b,
        name="Owner B",
        nationality=None,
        residence=None,
        contact=None,
        dob=None,
        address=None,
        research_interests=None,
        privacy_settings={},
    )
    session.commit()

    profile_a = repository.get(session, user_id=owner_a)
    profile_b = repository.get(session, user_id=owner_b)

    assert profile_a is not None
    assert profile_b is not None
    assert profile_a.name == "Owner A"
    assert profile_b.name == "Owner B"
    assert profile_a.user_id != profile_b.user_id
    session.close()
    engine.dispose()


def test_profile_persists_after_reopening_database(tmp_path: Path) -> None:
    path = tmp_path / "persistent.db"
    factory, engine = _session_factory(path)
    service = ProfileService(ProfileRepository())
    user_id = uuid.uuid4()
    session = factory()
    service.create(session, user_id=user_id, values=_profile_values())
    session.commit()
    session.close()
    engine.dispose()

    reopened_factory, reopened_engine = _session_factory(path)
    reopened = reopened_factory()
    loaded = service.get(reopened, user_id=user_id)

    assert loaded.name == "A. Student"
    reopened.close()
    reopened_engine.dispose()


def test_profile_api_create_get_and_patch(tmp_path: Path) -> None:
    factory, engine = _session_factory(tmp_path / "api.db")
    service = ProfileService(ProfileRepository())
    user_id = uuid.uuid4()
    app = FastAPI()
    app.include_router(profiles_router)
    app.state.profile_service = service

    def override_session() -> Generator[Session]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=user_id,
        email="student@example.com",
        roles=("student",),
    )
    app.dependency_overrides[require_csrf] = lambda: None

    with TestClient(app) as client:
        payload = _profile_values()
        payload["dob"] = "2000-01-02"
        created = client.post("/me/profile", json=payload)
        loaded = client.get("/me/profile")
        patched = client.patch(
            "/me/profile",
            json={"country": "Canada", "educational_goals": "AI policy"},
        )

    assert created.status_code == 201
    assert created.json()["user_id"] == str(user_id)
    assert loaded.status_code == 200
    assert loaded.json()["country"] == "United Kingdom"
    assert patched.status_code == 200
    assert patched.json()["country"] == "Canada"
    assert patched.json()["educational_goals"] == "AI policy"
    engine.dispose()
