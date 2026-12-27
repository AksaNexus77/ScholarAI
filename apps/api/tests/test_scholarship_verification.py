"""Scholarship verification evidence, A1 rule, expiry, and review tests (Model 12)."""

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
from scholar.modules.identity.infrastructure.models import Role, User, UserRole
from scholar.modules.identity.public import CurrentUser, require_csrf
from scholar.modules.scholarships.api.verification_router import get_current_account
from scholar.modules.scholarships.api.verification_router import router as verification_router
from scholar.modules.scholarships.application.verification_service import (
    NEEDS_VERIFICATION,
    SOURCE_UNAVAILABLE,
    VERIFIED,
    VERIFIED_FULLY_FUNDED,
    VerificationService,
)
from scholar.modules.scholarships.infrastructure.models import (
    Scholarship,
    ScholarshipClaim,
    ScholarshipCycle,
    ScholarshipSource,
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


def _seed_cycle(
    session: Session,
    *,
    deadline: datetime | None = None,
    timezone_name: str = "Asia/Karachi",
) -> tuple[Scholarship, ScholarshipCycle]:
    scholarship = Scholarship(
        name="Test Master's Fellowship",
        organisation="Example University",
        country="Pakistan",
        official_url="https://ex.edu/fellowship",
    )
    session.add(scholarship)
    session.flush()
    cycle = ScholarshipCycle(
        scholarship_id=scholarship.id,
        intake="2027",
        deadline_at=deadline or (_now() + timedelta(days=120)),
        timezone=timezone_name,
        funding_status="funding_needs_verification",
        verified_status="needs_verification",
    )
    session.add(cycle)
    session.flush()
    return scholarship, cycle


def _add_source(
    session: Session,
    cycle: ScholarshipCycle,
    *,
    official: bool,
    content: str,
) -> ScholarshipSource:
    source = ScholarshipSource(
        cycle_id=cycle.id,
        url="https://ex.edu/fellowship",
        official=official,
        fetched_at=_now(),
        content_hash="hash",
        snapshot_key=content,
        content=content,
    )
    session.add(source)
    session.flush()
    return source


def _add_claim(
    session: Session,
    cycle: ScholarshipCycle,
    source: ScholarshipSource,
    *,
    kind: str,
    value: dict[str, object],
    quote: str,
) -> None:
    session.add(
        ScholarshipClaim(
            cycle_id=cycle.id,
            source_id=source.id,
            kind=kind,
            value=value,
            quote=quote,
        )
    )
    session.flush()


def _seed_evidence(
    session: Session,
    cycle: ScholarshipCycle,
    *,
    official: bool = True,
    living: bool = True,
) -> None:
    content = (
        "All tuition fees are covered. Monthly living stipend is provided."
        if living
        else "All tuition fees are covered."
    )
    source = _add_source(session, cycle, official=official, content=content)
    _add_claim(
        session,
        cycle,
        source,
        kind="full_tuition",
        value={"covered": True},
        quote="All tuition fees are covered.",
    )
    if living:
        _add_claim(
            session,
            cycle,
            source,
            kind="living_support",
            value={"covered": True},
            quote="Monthly living stipend is provided.",
        )


def _user(session: Session, email: str, roles: tuple[str, ...]) -> uuid.UUID:
    role_records = []
    for name in roles:
        role = session.scalar(select(Role).where(Role.name == name))
        if role is None:
            role = Role(name=name)
            session.add(role)
            session.flush()
        role_records.append(role)
    user = User(email=email, password_hash="x", status="active")  # noqa: S106 - test fixture
    session.add(user)
    session.flush()
    for role in role_records:
        session.add(UserRole(user_id=user.id, role_id=role.id))
    session.flush()
    return user.id


def _api(
    factory: sessionmaker[Session], user_id: uuid.UUID, roles: tuple[str, ...]
) -> FastAPI:
    app = FastAPI()
    app.include_router(verification_router, prefix="/scholarships")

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
    app.dependency_overrides[get_current_account] = lambda: CurrentUser(
        id=user_id, email="admin@example.com", roles=roles
    )
    app.dependency_overrides[require_csrf] = lambda: None
    return app


def test_a1_requires_both_tuition_and_living(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "v1.db")
    session = factory()
    _, cycle = _seed_cycle(session)
    _seed_evidence(session, cycle, living=False)
    session.commit()
    outcome = VerificationService(session).evaluate(cycle_id=cycle.id)
    assert outcome.funding_status == "funding_needs_verification"
    assert outcome.verified_status == NEEDS_VERIFICATION
    engine.dispose()


def test_a1_with_both_and_official_is_verified(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "v2.db")
    session = factory()
    _, cycle = _seed_cycle(session)
    _seed_evidence(session, cycle)
    session.commit()
    outcome = VerificationService(session).evaluate(cycle_id=cycle.id)
    assert outcome.funding_status == VERIFIED_FULLY_FUNDED
    assert outcome.verified_status == VERIFIED
    assert outcome.verified_at is not None
    engine.dispose()


def test_non_official_source_is_source_unavailable(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "v3.db")
    session = factory()
    _, cycle = _seed_cycle(session)
    _seed_evidence(session, cycle, official=False)
    session.commit()
    outcome = VerificationService(session).evaluate(cycle_id=cycle.id)
    assert outcome.verified_status == SOURCE_UNAVAILABLE
    engine.dispose()


def test_expired_deadline_is_expired(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "v4.db")
    session = factory()
    _, cycle = _seed_cycle(session, deadline=_now() - timedelta(days=1))
    _seed_evidence(session, cycle)
    session.commit()
    outcome = VerificationService(session).evaluate(cycle_id=cycle.id)
    assert outcome.verified_status == "expired"
    engine.dispose()


def test_revision_increments_on_reverify(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "v5.db")
    session = factory()
    _, cycle = _seed_cycle(session)
    _seed_evidence(session, cycle)
    session.commit()
    service = VerificationService(session)
    service.evaluate(cycle_id=cycle.id)
    first = cycle.revision
    service.evaluate(cycle_id=cycle.id)
    assert cycle.revision == first + 1
    engine.dispose()


def test_admin_verify_and_student_read(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "api.db")
    session = factory()
    _, cycle = _seed_cycle(session)
    _seed_evidence(session, cycle)
    session.commit()
    cycle_id = cycle.id
    admin_id = _user(session, "admin@example.com", ("admin", "student"))
    session.commit()
    engine.dispose()

    app = _api(factory, admin_id, ("admin", "student"))
    with TestClient(app) as client:
        resp = client.post(f"/scholarships/admin/cycles/{cycle_id}/verify")
        assert resp.status_code == 202
        body = resp.json()
        assert body["verified_status"] == VERIFIED
        assert body["funding_status"] == VERIFIED_FULLY_FUNDED
        assert body["revision"] >= 2
        read = client.get(f"/scholarships/cycles/{cycle_id}")
        assert read.status_code == 200
        assert read.json()["verified_status"] == VERIFIED
    engine.dispose()


def test_student_cannot_trigger_verification(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "api2.db")
    session = factory()
    _, cycle = _seed_cycle(session)
    session.commit()
    cycle_id = cycle.id
    student_id = _user(session, "student@example.com", ("student",))
    session.commit()
    engine.dispose()

    app = _api(factory, student_id, ("student",))
    with TestClient(app) as client:
        resp = client.post(f"/scholarships/admin/cycles/{cycle_id}/verify")
        assert resp.status_code == 403
    engine.dispose()


def test_review_queue_lists_open_items(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "api3.db")
    session = factory()
    _, cycle = _seed_cycle(session)
    _add_source(session, cycle, official=True, content="t")
    # A claim with a non-empty quote is fine; create an open review directly.
    from scholar.modules.scholarships.infrastructure.models import VerificationReview

    session.add(
        VerificationReview(cycle_id=cycle.id, reason="conflicting funding values", status="open")
    )
    session.commit()
    admin_id = _user(session, "admin2@example.com", ("admin",))
    session.commit()
    engine.dispose()

    app = _api(factory, admin_id, ("admin",))
    with TestClient(app) as client:
        resp = client.get("/scholarships/admin/review-queue")
        assert resp.status_code == 200
        items = resp.json()
        assert any(item["reason"] == "conflicting funding values" for item in items)
    engine.dispose()