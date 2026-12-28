"""Application approval/submission security: exact-version approval, voiding, state machine.

Model 17.
"""

from __future__ import annotations

import hashlib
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
from scholar.modules.applications.api.approval_router import router as approval_router
from scholar.modules.applications.domain.approval import (
    TransitionError,
    can_transition,
    transition,
)
from scholar.modules.applications.infrastructure.models import (
    Application,
    ApplicationVersion,
)
from scholar.modules.identity.infrastructure.models import Role, User, UserRole
from scholar.modules.identity.public import CurrentUser, get_current_user, require_csrf
from scholar.modules.profiles.infrastructure.models import StudentProfile
from scholar.modules.scholarships.infrastructure.models import (
    Scholarship,
    ScholarshipCycle,
    ScholarshipRequirement,
)


def _factory(path: Path) -> tuple[sessionmaker[Session], Engine]:
    import importlib

    importlib.import_module("scholar.modules.identity.infrastructure.models")
    importlib.import_module("scholar.modules.profiles.infrastructure.models")
    importlib.import_module("scholar.modules.documents.infrastructure.models")
    importlib.import_module("scholar.modules.scholarships.infrastructure.models")
    importlib.import_module("scholar.modules.applications.infrastructure.models")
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


def _seed(session: Session, user_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """Return (application_id, version_id, cycle_id)."""
    session.add(StudentProfile(user_id=user_id, name="Alex", nationality="Pakistani"))
    scholarship = Scholarship(
        name="MSec", organisation="U", country="Pakistan", official_url="https://ex.edu/a"
    )
    session.add(scholarship)
    session.flush()
    cycle = ScholarshipCycle(
        scholarship_id=scholarship.id,
        intake="2027",
        deadline_at=datetime.now(UTC) + timedelta(days=100),
        timezone="Asia/Karachi",
        funding_status="funding_needs_verification",
        verified_status="needs_verification",
    )
    session.add(cycle)
    session.flush()
    session.add(
        ScholarshipRequirement(
            cycle_id=cycle.id, kind="eligibility", rule={"min_gpa": 0}, mandatory=True
        )
    )
    application = Application(user_id=user_id, cycle_id=cycle.id, status="ready_for_review")
    session.add(application)
    session.flush()
    version = ApplicationVersion(
        application_id=application.id,
        user_id=user_id,
        number=1,
        hash=hashlib.sha256(b"v1").hexdigest(),
        destination={"fields": []},
    )
    session.add(version)
    session.commit()
    return application.id, version.id, cycle.id


def _api(tmp_path: Path, user_id: uuid.UUID, factory: sessionmaker[Session]) -> FastAPI:
    app = FastAPI()
    app.include_router(approval_router, prefix="/applications")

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


def _setup(
    tmp_path: Path,
) -> tuple[sessionmaker[Session], uuid.UUID, uuid.UUID, uuid.UUID]:
    factory, engine = _factory(tmp_path / "a.db")
    session = factory()
    user = _user(session, "s@example.com")
    application_id, version_id, _cycle_id = _seed(session, user)
    session.commit()
    engine.dispose()
    return factory, application_id, version_id, user


def test_state_machine_rejects_illegal() -> None:
    assert can_transition("awaiting_approval", "submitted")
    assert can_transition("submitted", "accepted")
    assert not can_transition("accepted", "submitted")
    assert not can_transition("accepted", "preparing")
    try:
        transition("accepted", "preparing")
        raise AssertionError("should have raised")
    except TransitionError:
        pass


def test_cannot_submit_without_approval(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    app = _api(tmp_path, user, factory)
    with TestClient(app) as client:
        fake = str(uuid.uuid4())
        resp = client.post(
            f"/applications/{application_id}/submit",
            json={"version_id": str(version_id), "approval_id": fake},
        )
        assert resp.status_code in (403, 404, 409)


def test_approve_then_submit_succeeds(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    app = _api(tmp_path, user, factory)
    with TestClient(app) as client:
        approved = client.post(f"/applications/{application_id}/versions/{version_id}/approve")
        assert approved.status_code == 200
        approval = approved.json()
        assert approval["version_id"] == str(version_id)

        submitted = client.post(
            f"/applications/{application_id}/submit",
            json={"version_id": str(version_id), "approval_id": approval["approval_id"]},
        )
        assert submitted.status_code == 200
        body = submitted.json()
        assert body["status"] in ("submitted", "submission_unconfirmed")
        assert body["submission_state"] == "unconfirmed"  # no adapter -> not fabricated


def test_submit_with_wrong_version_approval_rejected(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    session = factory()
    # Create a second version for the same application.
    v2 = ApplicationVersion(
        application_id=application_id,
        user_id=user,
        number=2,
        hash=hashlib.sha256(b"v2").hexdigest(),
        destination={},
    )
    session.add(v2)
    session.commit()
    v2_id = v2.id
    session.close()

    app = _api(tmp_path, user, factory)
    with TestClient(app) as client:
        # Approve version 2, then try to submit version 1 with that approval.
        approved = client.post(f"/applications/{application_id}/versions/{v2_id}/approve")
        approval = approved.json()
        resp = client.post(
            f"/applications/{application_id}/submit",
            json={"version_id": str(version_id), "approval_id": approval["approval_id"]},
        )
        assert resp.status_code == 409
        assert resp.json()["code"] == "approval_version_mismatch"


def test_approval_is_single_use(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    app = _api(tmp_path, user, factory)
    with TestClient(app) as client:
        approved = client.post(f"/applications/{application_id}/versions/{version_id}/approve")
        approval_id = approved.json()["approval_id"]
        first = client.post(
            f"/applications/{application_id}/submit",
            json={"version_id": str(version_id), "approval_id": approval_id},
        )
        assert first.status_code == 200
        second = client.post(
            f"/applications/{application_id}/submit",
            json={"version_id": str(version_id), "approval_id": approval_id},
        )
        assert second.status_code == 409
        assert second.json()["code"] == "approval_already_used"


def test_other_user_cannot_submit(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    session = factory()
    other = _user(session, "other@example.com")
    session.commit()
    session.close()
    # Approve as owner.
    app = _api(tmp_path, user, factory)
    with TestClient(app) as client:
        approved = client.post(f"/applications/{application_id}/versions/{version_id}/approve")
        approval_id = approved.json()["approval_id"]
    # Other user attempts submit with that approval.
    app2 = _api(tmp_path, other, factory)
    with TestClient(app2) as client2:
        resp = client2.post(
            f"/applications/{application_id}/submit",
            json={"version_id": str(version_id), "approval_id": approval_id},
        )
        assert resp.status_code in (403, 404, 409)
