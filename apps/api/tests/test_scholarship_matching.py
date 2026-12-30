"""Matching rules, eligibility gating, ranking, and API tests (Model 14)."""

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
from scholar.modules.assessment.api.matching_router import router as matching_router
from scholar.modules.assessment.application.matching_service import MatchingService
from scholar.modules.assessment.application.service import EligibilityService
from scholar.modules.assessment.domain.matching import (
    MatchingInputs,
    compute_match,
    rank,
)
from scholar.modules.assessment.domain.rules import StudentFact
from scholar.modules.identity.infrastructure.models import Role, User, UserRole
from scholar.modules.identity.public import CurrentUser, get_current_user, require_csrf
from scholar.modules.profiles.infrastructure.models import (
    AcademicField,
    AcademicRecord,
    PreferredField,
    StudentProfile,
)
from scholar.modules.scholarships.infrastructure.models import (
    Scholarship,
    ScholarshipCycle,
    ScholarshipField,
    ScholarshipRequirement,
)


def _factory(path: Path) -> tuple[sessionmaker[Session], Engine]:
    import importlib

    importlib.import_module("scholar.modules.identity.infrastructure.models")
    importlib.import_module("scholar.modules.profiles.infrastructure.models")
    importlib.import_module("scholar.modules.documents.infrastructure.models")
    importlib.import_module("scholar.modules.scholarships.infrastructure.models")
    importlib.import_module("scholar.modules.scholarships.infrastructure.discovery_models")
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, class_=Session), engine


def _now() -> datetime:
    return datetime.now(UTC)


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


def _seed_opportunity(
    session: Session,
    *,
    country: str = "Pakistan",
    funding_status: str = "verified_fully_funded",
    field_ids: list[uuid.UUID] | None = None,
) -> tuple[Scholarship, ScholarshipCycle]:
    scholarship = Scholarship(
        name="MSc Data Science",
        organisation="Univ",
        country=country,
        official_url="https://ex.edu/ds",
    )
    session.add(scholarship)
    session.flush()
    cycle = ScholarshipCycle(
        scholarship_id=scholarship.id,
        intake="2027",
        deadline_at=_now() + timedelta(days=200),
        timezone="Asia/Karachi",
        funding_status=funding_status,
        verified_at=_now(),
        verified_status="verified",
    )
    session.add(cycle)
    session.flush()
    session.add(
        ScholarshipRequirement(
            cycle_id=cycle.id, kind="eligibility", rule={"min_gpa": 0}, mandatory=True
        )
    )
    if field_ids:
        for field_id in field_ids:
            session.add(ScholarshipField(scholarship_id=scholarship.id, field_id=field_id))
    session.flush()
    return scholarship, cycle


def _seed_student(
    session: Session,
    user_id: uuid.UUID,
    *,
    field_id: uuid.UUID | None = None,
    country: str = "Pakistan",
    gpa: float = 3.5,
) -> None:
    session.add(
        StudentProfile(
            user_id=user_id, nationality="Pakistani", residence=country, name="Student"
        )
    )
    session.add(
        AcademicRecord(
            user_id=user_id,
            level="bachelors",
            grade=gpa,
            scale=4.0,
            grading_system="gpa",
            graduation_status="graduated",
        )
    )
    if field_id is not None:
        session.add(PreferredField(user_id=user_id, field_id=field_id))


def _assess(session: Session, user_id: uuid.UUID, cycle_id: uuid.UUID) -> uuid.UUID:
    facts = StudentFact(
        nationality="Pakistani",
        degree_level="bachelors",
        fields=[],
        language_tests=[],
        has_documents=True,
        gpa=3.5,
        gpa_scale=4.0,
    )
    result = EligibilityService(session).evaluate(
        user_id=user_id, cycle_id=cycle_id, student=facts
    )
    return uuid.UUID(str(result["id"]))


def _api(
    tmp_path: Path,
    user_id: uuid.UUID,
    factory: sessionmaker[Session],
    *,
    override_csrf: bool = True,
) -> FastAPI:
    app = FastAPI()
    app.include_router(matching_router, prefix="/assessment")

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
        id=user_id, email="s@example.com", roles=("student",)
    )
    if override_csrf:
        app.dependency_overrides[require_csrf] = lambda: None
    return app


def test_compute_match_hard_gates_ineligible() -> None:
    result = compute_match(
        MatchingInputs(
            eligible=False,
            assessment_known=True,
            preferred_field_ids=set(),
            scholarship_field_ids={"a"},
        )
    )
    assert result.outcome == "ineligible"
    assert result.score == 0


def test_compute_match_unknown_when_not_assessed() -> None:
    result = compute_match(
        MatchingInputs(
            eligible=False,
            assessment_known=False,
            preferred_field_ids=set(),
            scholarship_field_ids={"a"},
        )
    )
    assert result.outcome == "unknown"
    assert "eligibility" in result.missing


def test_compute_match_scores_field_overlap() -> None:
    result = compute_match(
        MatchingInputs(
            eligible=True,
            assessment_known=True,
            preferred_field_ids={"f1"},
            scholarship_field_ids={"f1", "f2"},
            country="Pakistan",
            student_country="Pakistan",
            funding_status="verified_fully_funded",
        )
    )
    assert result.outcome == "matched"
    # 40 field + 20 country + 15 funding + 25 academic = 100
    assert result.score == 100


def test_rank_orders_by_score() -> None:
    ranked = rank(
        [
            (
                1,
                compute_match(
                    MatchingInputs(
                        True,
                        True,
                        set(),
                        [],
                        {"f1"},
                        "Pakistan",
                        "Pakistan",
                        "verified_fully_funded",
                    )
                ),
            ),
            (
                2,
                compute_match(
                    MatchingInputs(
                        True, True, set(), [], set(), "Pakistan", "Pakistan", "not_fully_funded"
                    )
                ),
            ),
        ]
    )
    assert ranked[0][1].score > ranked[1][1].score


def test_matching_persists_and_reeval_is_idempotent(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "m1.db")
    session = factory()
    from scholar.modules.profiles.infrastructure.models import AcademicField

    field = AcademicField(level="category", name="Computer Science")
    session.add(field)
    session.flush()
    student = _user(session, "student@example.com")
    _seed_student(session, student, field_id=field.id)
    _opportunity, cycle = _seed_opportunity(session, field_ids=[field.id])
    session.commit()
    assessment_id = _assess(session, student, cycle.id)
    session.commit()

    service = MatchingService(session)
    first = service.evaluate(user_id=student, assessment_id=assessment_id)
    second = service.evaluate(user_id=student, assessment_id=assessment_id)
    session.commit()
    assert first.score == second.score
    assert first.id == second.id  # updated in place, no duplicate
    ranked = service.rank_all(user_id=student)
    assert len(ranked) == 1
    engine.dispose()


def test_reevaluate_after_profile_change(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "m2.db")
    session = factory()
    field = AcademicField(level="category", name="Mathematics")
    session.add(field)
    session.flush()
    student = _user(session, "s2@example.com")
    _seed_student(session, student, field_id=field.id)
    _opportunity, cycle = _seed_opportunity(session, field_ids=[field.id])
    session.commit()
    assessment_id = _assess(session, student, cycle.id)
    session.commit()

    service = MatchingService(session)
    service.evaluate(user_id=student, assessment_id=assessment_id)
    # Change the preferred field to one the opportunity does not cover.
    from sqlalchemy import delete

    session.execute(delete(PreferredField).where(PreferredField.user_id == student))
    other_field = AcademicField(level="category", name="History")
    session.add(other_field)
    session.flush()
    session.add(PreferredField(user_id=student, field_id=other_field.id))
    session.flush()
    after = service.reevaluate(user_id=student)
    assert any(m.assessment_id == assessment_id for m in after)
    # Preference immutability: matching does not write preferences.
    remaining = session.scalar(
        select(PreferredField).where(PreferredField.user_id == student)
    )
    assert remaining is not None and remaining.field_id == other_field.id
    engine.dispose()


def test_api_list_and_match(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "api.db")
    session = factory()
    field = AcademicField(level="category", name="Computer Science")
    session.add(field)
    session.flush()
    student = _user(session, "api@example.com")
    _seed_student(session, student, field_id=field.id)
    _opportunity, cycle = _seed_opportunity(session, field_ids=[field.id])
    session.commit()
    assessment_id = _assess(session, student, cycle.id)
    session.commit()
    engine.dispose()

    app = _api(tmp_path, student, factory)
    with TestClient(app) as client:
        reevaluated = client.post("/assessment/reevaluate")
        assert reevaluated.status_code == 200
        assert reevaluated.json()["reevaluated"] == 1
        persisted = client.get("/assessment/matches")
        assert persisted.status_code == 200
        assert persisted.json()["count"] == 1

        matched = client.post(f"/assessment/assessments/{assessment_id}/match")
        assert matched.status_code == 201
        body = matched.json()
        assert body["outcome"] == "matched"
        assert body["score"] == 100

        listed = client.get("/assessment/matches")
        assert listed.status_code == 200
        assert listed.json()["count"] >= 1
        assert listed.json()["matches"][0]["score"] == 100

    no_csrf_app = _api(tmp_path, student, factory, override_csrf=False)
    with TestClient(no_csrf_app) as client:
        assert (
            client.post(f"/assessment/assessments/{assessment_id}/match").status_code
            == 401
        )
        assert client.post("/assessment/reevaluate").status_code == 401
    engine.dispose()