"""Eligibility assessment rule engine, persistence, determinism, and API tests (Model 13)."""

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
from scholar.modules.assessment.api.router import router as assessment_router
from scholar.modules.assessment.application.service import EligibilityService
from scholar.modules.assessment.domain.rules import (
    CriterionResult,
    StudentFact,
    overall_status,
)
from scholar.modules.identity.infrastructure.models import Role, User, UserRole
from scholar.modules.identity.public import CurrentUser, get_current_user, require_csrf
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


def _cycle(
    session: Session,
    *,
    requirements: list[tuple[str, dict[str, object]]],
    verified_status: str = "verified",
) -> ScholarshipCycle:
    scholarship = Scholarship(
        name="MSc Test",
        organisation="Univ",
        country="Pakistan",
        official_url="https://ex.edu/msc",
    )
    session.add(scholarship)
    session.flush()
    cycle = ScholarshipCycle(
        scholarship_id=scholarship.id,
        intake="2027",
        deadline_at=_now() + timedelta(days=100),
        timezone="Asia/Karachi",
        funding_status=(
            "verified_fully_funded"
            if verified_status == "verified"
            else "funding_needs_verification"
        ),
        verified_at=_now() if verified_status == "verified" else None,
        verified_status=verified_status,
    )
    session.add(cycle)
    session.flush()
    for kind, rule in requirements:
        session.add(
            ScholarshipRequirement(
                cycle_id=cycle.id, kind=kind, rule=rule, mandatory=True
            )
        )
    session.flush()
    return cycle


def _facts(**overrides: object) -> StudentFact:
    base: dict[str, object] = {
        "nationality": "Pakistani",
        "degree_level": "bachelors",
        "fields": ["computer science"],
        "language_tests": [{"test": "ielts", "score": 7.0, "expires_on": None}],
        "has_documents": True,
        "gpa": 3.5,
        "gpa_scale": 4.0,
    }
    base.update(overrides)
    return StudentFact(**base)  # type: ignore[arg-type]


def test_rules_eligible_fully(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a1.db")
    session = factory()
    cycle = _cycle(
        session,
        requirements=[
            ("nationality", {"allow": ["Pakistani"]}),
            ("eligibility", {"degree_allow": ["bachelors", "masters"]}),
            ("eligibility", {"min_gpa": 80}),
        ],
    )
    result = EligibilityService(session).evaluate(
        user_id=uuid.uuid4(), cycle_id=cycle.id, student=_facts()
    )
    assert result["result"] == "eligible"
    engine.dispose()


def test_rules_ineligible_nationality(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a2.db")
    session = factory()
    cycle = _cycle(
        session,
        requirements=[("nationality", {"allow": ["Canadian"]})],
    )
    result = EligibilityService(session).evaluate(
        user_id=uuid.uuid4(), cycle_id=cycle.id, student=_facts()
    )
    assert result["result"] == "ineligible"
    engine.dispose()


def test_missing_information_is_not_eligible(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a3.db")
    session = factory()
    cycle = _cycle(
        session,
        requirements=[("eligibility", {"min_gpa": 80})],
    )
    result = EligibilityService(session).evaluate(
        user_id=uuid.uuid4(),
        cycle_id=cycle.id,
        student=_facts(gpa=None, gpa_scale=None),
    )
    assert result["result"] == "unknown"
    missing = result["missing_information"]
    items = missing if isinstance(missing, list) else []
    assert any(item["kind"] == "eligibility" for item in items)
    engine.dispose()


def test_unverified_cycle_needs_verification(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a4.db")
    session = factory()
    cycle = _cycle(
        session,
        requirements=[("nationality", {"allow": ["Pakistani"]})],
        verified_status="needs_verification",
    )
    result = EligibilityService(session).evaluate(
        user_id=uuid.uuid4(), cycle_id=cycle.id, student=_facts()
    )
    assert result["result"] == "unknown"
    engine.dispose()


def test_deterministic_input_hash(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "a5.db")
    session = factory()
    cycle = _cycle(session, requirements=[("nationality", {"allow": ["Pakistani"]})])
    user_id = uuid.uuid4()
    first = EligibilityService(session).evaluate(
        user_id=user_id, cycle_id=cycle.id, student=_facts()
    )
    second = EligibilityService(session).evaluate(
        user_id=user_id, cycle_id=cycle.id, student=_facts()
    )
    assert first["input_hash"] == second["input_hash"]
    assert first["id"] == second["id"]
    engine.dispose()


def test_overall_status_unknown_never_passes() -> None:
    criteria = [
        CriterionResult("eligibility", "insufficient_information", "missing")
    ]
    assert overall_status(criteria) == "unknown"


def _api(
    tmp_path: Path,
    user_id: uuid.UUID,
    factory: sessionmaker[Session],
    *,
    override_csrf: bool = True,
) -> FastAPI:
    app = FastAPI()
    app.include_router(assessment_router, prefix="/assessment")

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


def test_api_assess_and_isolation(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "api.db")
    session = factory()
    cycle = _cycle(
        session,
        requirements=[("nationality", {"allow": ["Pakistani"]})],
    )
    session.commit()
    cycle_id = cycle.id
    owner = _user(session, "owner@example.com")
    other = _user(session, "other@example.com")
    session.commit()
    engine.dispose()

    app = _api(tmp_path, owner, factory)
    with TestClient(app) as client:
        resp = client.post(
            f"/assessment/cycles/{cycle_id}/assess",
            json={
                "nationality": "Pakistani",
                "degree_level": "bachelors",
                "gpa": 3.5,
                "gpa_scale": 4.0,
                "has_documents": True,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["result"] == "eligible"
        assessment_id = body["id"]

        # The assessment survives the request transaction.
        read = client.get(f"/assessment/assessments/{assessment_id}")
        assert read.status_code == 200
        assert read.json()["id"] == assessment_id

        # The other student cannot read the owner's assessment.
        app2 = _api(tmp_path, other, factory)
        with TestClient(app2) as client2:
            denied = client2.get(f"/assessment/assessments/{assessment_id}")
            assert denied.status_code == 404

    no_csrf_app = _api(tmp_path, owner, factory, override_csrf=False)
    with TestClient(no_csrf_app) as client:
        denied = client.post(f"/assessment/cycles/{cycle_id}/assess", json={})
        assert denied.status_code == 401
    engine.dispose()