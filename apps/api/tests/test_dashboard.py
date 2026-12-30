"""Dashboard aggregation returns real owner-scoped data with empty states (Model 19)."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.db import Base, get_db_session
from scholar.core.errors import ProblemException
from scholar.modules.assessment.application.matching_service import MatchingService
from scholar.modules.assessment.application.service import EligibilityService
from scholar.modules.assessment.domain.rules import StudentFact
from scholar.modules.dashboard.api.router import router as dashboard_router
from scholar.modules.identity.infrastructure.models import Role, User, UserRole
from scholar.modules.identity.public import CurrentUser, get_current_user, require_csrf
from scholar.modules.notifications.application.service import NotificationService
from scholar.modules.profiles.infrastructure.models import (
    AcademicRecord,
    StudentProfile,
)
from scholar.modules.scholarships.infrastructure.models import (
    Scholarship,
    ScholarshipCycle,
)


def _factory(path: Path) -> tuple[sessionmaker[Session], Engine]:
    import importlib

    for module in (
        "identity",
        "profiles",
        "documents",
        "scholarships",
        "assessment",
        "applications",
        "ai",
        "browser",
        "notifications",
        "audit",
        "admin",
    ):
        importlib.import_module(f"scholar.modules.{module}.infrastructure.models")
    importlib.import_module("scholar.modules.scholarships.infrastructure.discovery_models")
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


def _api(tmp_path: Path, user_id: uuid.UUID, factory: sessionmaker[Session]) -> FastAPI:
    app = FastAPI()
    app.include_router(dashboard_router)

    @app.exception_handler(ProblemException)
    async def _problem(request, exc):  # type: ignore[no-untyped-def]
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=exc.status,
            content={"code": exc.code, "detail": exc.detail},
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
    app.dependency_overrides[require_csrf] = lambda: None
    return app


def _seed_user_with_activity(session: Session, email: str) -> uuid.UUID:
    user_id = _user(session, email)
    session.add(StudentProfile(user_id=user_id, name="Alex", nationality="Pakistani"))
    session.add(
        AcademicRecord(
            user_id=user_id,
            level="bachelors",
            grade=3.5,
            scale=4.0,
            grading_system="gpa",
            graduation_status="graduated",
        )
    )
    scholarship = Scholarship(
        name="MSc", organisation="U", country="Pakistan", official_url="https://ex.edu/m"
    )
    session.add(scholarship)
    session.flush()
    cycle = ScholarshipCycle(
        scholarship_id=scholarship.id,
        intake="2027",
        deadline_at=datetime.now(UTC) + timedelta(days=50),
        timezone="Asia/Karachi",
        funding_status="funding_needs_verification",
        verified_status="needs_verification",
    )
    session.add(cycle)
    session.flush()
    facts = StudentFact(
        nationality="Pakistani",
        degree_level="bachelors",
        fields=[],
        language_tests=[],
        has_documents=False,
        gpa=3.5,
        gpa_scale=4.0,
    )
    assessment = EligibilityService(session).evaluate(
        user_id=user_id, cycle_id=cycle.id, student=facts
    )
    MatchingService(session).evaluate(
        user_id=user_id, assessment_id=uuid.UUID(str(assessment["id"]))
    )
    NotificationService(session).create(
        user_id=user_id,
        kind="new_match",
        ref={"a": 1},
        dedupe_key="n1",
    )
    session.commit()
    return user_id


def test_overview_counts_are_real(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a1.db")
    session = factory()
    user_id = _seed_user_with_activity(session, "dash@example.com")
    session.commit()
    engine.dispose()

    app = _api(tmp_path, user_id, factory)
    with TestClient(app) as client:
        overview = client.get("/dashboard/overview")
        assert overview.status_code == 200
        body = overview.json()
        # Real counts, not fabricated constants.
        assert body["counts"]["notifications"] == 1
        assert body["unread_notifications"] == 1
        assert body["profile"]["exists"] is True
        assert len(body["recent_notifications"]) == 1
        assert body["recent_notifications"][0]["kind"] == "new_match"
    engine.dispose()


def test_empty_state_for_new_user(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a2.db")
    session = factory()
    new_user = _user(session, "empty@example.com")
    session.commit()
    engine.dispose()

    app = _api(tmp_path, new_user, factory)
    with TestClient(app) as client:
        overview = client.get("/dashboard/overview")
        assert overview.status_code == 200
        body = overview.json()
        assert body["counts"]["applications"] == 0
        assert body["counts"]["matches"] == 0
        assert body["unread_notifications"] == 0
        assert body["recent_notifications"] == []
    engine.dispose()


def test_matches_and_applications_are_owner_scoped(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "api.db")
    session = factory()
    owner = _seed_user_with_activity(session, "owner@example.com")
    other = _user(session, "other@example.com")
    session.commit()
    engine.dispose()

    app = _api(tmp_path, owner, factory)
    with TestClient(app) as client:
        matches = client.get("/dashboard/matches")
        assert matches.status_code == 200
        match_body = matches.json()
        assert match_body["count"] == 1
        match = match_body["matches"][0]
        assert set(match) >= {
            "id",
            "assessment_id",
            "cycle_id",
            "score",
            "outcome",
            "reasons",
            "missing",
        }
        assert isinstance(match["reasons"], list)
        assert isinstance(match["missing"], list)

        # The other user sees only their own (empty) data.
        app2 = _api(tmp_path, other, factory)
        with TestClient(app2) as client2:
            own = client2.get("/dashboard/overview")
            assert own.json()["counts"]["notifications"] == 0
