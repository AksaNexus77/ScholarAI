"""Application preparation: genuine-data drafts, checklist/progress, versions, isolation.

Model 16.
"""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TypedDict, cast

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.db import Base, get_db_session
from scholar.core.errors import ProblemException
from scholar.modules.applications.api.router import router as applications_router
from scholar.modules.applications.application.preparation_service import PreparationService
from scholar.modules.documents.infrastructure.models import DocumentVersion, StudentDocument
from scholar.modules.identity.infrastructure.models import Role, User, UserRole
from scholar.modules.identity.public import CurrentUser, get_current_user, require_csrf
from scholar.modules.profiles.infrastructure.models import (
    AcademicRecord,
    StudentProfile,
)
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


from typing import TypedDict


class _Draft(TypedDict):
    key: str
    label: str
    text: str
    origin: str


class _ChecklistItem(TypedDict):
    key: str
    label: str
    satisfied: bool
    missing: str | None


class _PrepareResult(TypedDict):
    application_id: str
    cycle_id: str
    status: str
    version_number: int
    version_hash: str
    checklist: list[_ChecklistItem]
    progress: dict[str, int]
    drafts: list[_Draft]


def _seed(session: Session, user_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    profile = StudentProfile(user_id=user_id, name="Alex Student", nationality="Pakistani")
    session.add(profile)
    session.add(
        AcademicRecord(
            user_id=user_id,
            level="bachelors",
            grade=3.6,
            scale=4.0,
            grading_system="gpa",
            graduation_status="graduated",
        )
    )
    scholarship = Scholarship(
        name="MSc Sample", organisation="Univ", country="Pakistan", official_url="https://ex.edu/s"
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
    # A documents requirement the student does not yet satisfy.
    session.add(
        ScholarshipRequirement(
            cycle_id=cycle.id, kind="documents", rule={"require": ["transcript"]}, mandatory=True
        )
    )
    session.commit()
    return cycle.id, user_id


def _api(
    tmp_path: Path,
    user_id: uuid.UUID,
    factory: sessionmaker[Session],
    *,
    override_csrf: bool = True,
) -> FastAPI:
    app = FastAPI()
    app.include_router(applications_router, prefix="/applications")

    @app.exception_handler(ProblemException)
    async def _problem(request, exc):  # type: ignore[no-untyped-def]  # noqa: ANN001, ARG001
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
    if override_csrf:
        app.dependency_overrides[require_csrf] = lambda: None
    return app


def test_prepare_creates_version_and_checklist(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a1.db")
    session = factory()
    cycle_id, user_id = _seed(session, uuid.uuid4())
    session.commit()
    engine.dispose()

    service = PreparationService(session)
    result = cast(_PrepareResult, service.prepare(user_id=user_id, cycle_id=cycle_id))
    assert result["progress"]["total"] >= 1
    assert result["version_number"] == 1
    assert len(result["version_hash"]) == 64
    # The transcript requirement is not satisfied (no documents) -> missing info.
    assert result["status"] == "missing_information"
    doc_item = next(item for item in result["checklist"] if item["key"] == "documents")
    assert doc_item["satisfied"] is False
    engine.dispose()


def test_document_requirement_maps_categories_and_ignores_deleted(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "docs.db")
    session = factory()
    cycle_id, user_id = _seed(session, uuid.uuid4())
    requirement = session.scalar(select(ScholarshipRequirement))
    assert requirement is not None
    requirement.rule = {"require": ["cv"]}
    document = StudentDocument(user_id=user_id, category="cv_resume")
    session.add(document)
    session.flush()
    version = DocumentVersion(
        document_id=document.id,
        user_id=user_id,
        number=1,
        file_name="cv.pdf",
        storage_key=f"test/{document.id}.pdf",
        sha256="0" * 64,
        mime="application/pdf",
        size=10,
    )
    session.add(version)
    session.flush()
    document.current_version_id = version.id
    session.commit()
    engine.dispose()

    service = PreparationService(session)
    result = cast(_PrepareResult, service.prepare(user_id=user_id, cycle_id=cycle_id))
    doc_item = next(item for item in result["checklist"] if item["key"] == "documents")
    assert doc_item["satisfied"] is True
    assert result["status"] == "ready_for_review"

    document.deleted_at = datetime.now(UTC)
    session.commit()
    result = cast(_PrepareResult, service.prepare(user_id=user_id, cycle_id=cycle_id))
    doc_item = next(item for item in result["checklist"] if item["key"] == "documents")
    assert doc_item["satisfied"] is False
    assert result["status"] == "missing_information"
    engine.dispose()


def test_drafts_use_only_genuine_data_and_mark_origin(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a2.db")
    session = factory()
    cycle_id, user_id = _seed(session, uuid.uuid4())
    session.commit()
    engine.dispose()

    service = PreparationService(session)
    result = cast(_PrepareResult, service.prepare(user_id=user_id, cycle_id=cycle_id))
    drafts = {d["key"]: d for d in result["drafts"]}
    assert "motivation_letter" in drafts and "statement_of_purpose" in drafts
    for draft in drafts.values():
        assert draft["origin"] == "ai_draft"
        # Drafts contain the genuine name and degree, not fabricated achievements.
        assert "Alex Student" in draft["text"]
        assert "bachelors" in draft["text"]
        assert "Review required" in draft["text"]
    engine.dispose()


def test_versions_are_append_only(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a3.db")
    session = factory()
    cycle_id, user_id = _seed(session, uuid.uuid4())
    session.commit()
    engine.dispose()

    service = PreparationService(session)
    first = cast(_PrepareResult, service.prepare(user_id=user_id, cycle_id=cycle_id))
    second = cast(_PrepareResult, service.prepare(user_id=user_id, cycle_id=cycle_id))
    assert second["version_number"] == first["version_number"] + 1
    versions = service.versions(
        application_id=uuid.UUID(first["application_id"]), user_id=user_id
    )
    assert len(versions) == 2
    assert versions[0]["number"] == 1 and versions[1]["number"] == 2
    engine.dispose()


def test_api_isolation(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "api.db")
    session = factory()
    cycle_id, owner = _seed(session, uuid.uuid4())
    other = _user(session, "other@example.com")
    session.commit()
    engine.dispose()

    app = _api(tmp_path, owner, factory)
    with TestClient(app) as client:
        prepared = client.post(f"/applications/cycles/{cycle_id}/prepare")
        assert prepared.status_code == 200
        application_id = prepared.json()["application_id"]
        owned = client.get(f"/applications/{application_id}/versions")
        assert owned.status_code == 200
        assert len(owned.json()) == 1

        # Another user's versions list for this application is empty/not found.
        app2 = _api(tmp_path, other, factory)
        with TestClient(app2) as client2:
            versions = client2.get(f"/applications/{application_id}/versions")
            # The endpoint is owner-scoped so a non-owner cannot read it.
            assert versions.status_code == 404

    no_csrf_app = _api(tmp_path, owner, factory, override_csrf=False)
    with TestClient(no_csrf_app) as client:
        denied = client.post(f"/applications/cycles/{cycle_id}/prepare")
        assert denied.status_code == 401