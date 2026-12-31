"""Application approval/submission security: exact-version approval, voiding, state machine.

Model 17.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.db import Base, get_db_session
from scholar.core.errors import ProblemException
from scholar.modules.applications.api.approval_router import router as approval_router
from scholar.modules.applications.application.approval_service import ApprovalService
from scholar.modules.applications.application.preparation_service import PreparationService
from scholar.modules.applications.domain.approval import (
    TransitionError,
    can_transition,
    transition,
)
from scholar.modules.applications.infrastructure.models import (
    Application,
    ApplicationApproval,
    ApplicationVersion,
    SubmissionRecord,
)
from scholar.modules.audit.infrastructure.models import AuditLog
from scholar.modules.identity.infrastructure.models import Role, User, UserRole
from scholar.modules.identity.public import (
    CurrentUser,
    get_current_account,
    get_current_user,
    require_csrf,
)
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


def _user(session: Session, email: str, roles: tuple[str, ...] = ("student",)) -> uuid.UUID:
    role_records = []
    for name in roles:
        role = session.scalar(select(Role).where(Role.name == name))
        if role is None:
            role = Role(name=name)
            session.add(role)
            session.flush()
        role_records.append(role)
    user = User(email=email, password_hash="x", status="active")  # noqa: S106
    session.add(user)
    session.flush()
    for role in role_records:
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


def _api(
    tmp_path: Path,
    user_id: uuid.UUID,
    factory: sessionmaker[Session],
    *,
    roles: tuple[str, ...] = ("student",),
    override_csrf: bool = True,
) -> FastAPI:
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
        id=user_id, email="a@example.com", roles=roles
    )
    app.dependency_overrides[get_current_account] = lambda: CurrentUser(
        id=user_id, email="a@example.com", roles=roles
    )
    if override_csrf:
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


def _audit_actions(factory: sessionmaker[Session]) -> list[AuditLog]:
    session = factory()
    try:
        return list(session.scalars(select(AuditLog).order_by(AuditLog.created_at)))
    finally:
        session.close()


def test_approval_requires_eligible_status_and_latest_version(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    session = factory()
    application = session.get(Application, application_id)
    assert application is not None
    application.status = "missing_information"
    session.commit()
    session.close()

    app = _api(tmp_path, user, factory)
    with TestClient(app) as client:
        rejected = client.post(f"/applications/{application_id}/versions/{version_id}/approve")
        assert rejected.status_code == 409
        assert rejected.json()["code"] == "invalid_state"

    session = factory()
    application = session.get(Application, application_id)
    assert application is not None
    application.status = "ready_for_review"
    v2 = ApplicationVersion(
        application_id=application_id,
        user_id=user,
        number=2,
        hash=hashlib.sha256(b"v2-approval").hexdigest(),
        destination={},
    )
    session.add(v2)
    session.commit()
    v2_id = v2.id
    session.close()

    with TestClient(app) as client:
        stale = client.post(f"/applications/{application_id}/versions/{version_id}/approve")
        assert stale.status_code == 409
        assert stale.json()["code"] == "stale_version"
        approved = client.post(f"/applications/{application_id}/versions/{v2_id}/approve")
        assert approved.status_code == 200
        assert approved.json()["version_id"] == str(v2_id)


def test_approval_submission_and_voiding_are_audited(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    app = _api(tmp_path, user, factory)
    with TestClient(app) as client:
        approved = client.post(f"/applications/{application_id}/versions/{version_id}/approve")
        assert approved.status_code == 200
        approval_id = approved.json()["approval_id"]
        submitted = client.post(
            f"/applications/{application_id}/submit",
            json={"version_id": str(version_id), "approval_id": approval_id},
        )
        assert submitted.status_code == 200
        assert submitted.json()["status"] == "submission_unconfirmed"

    session = factory()
    logs = list(session.scalars(select(AuditLog).order_by(AuditLog.created_at)))
    actions = [log.action for log in logs]
    assert "application.approval_created" in actions
    assert "application.approval_consumed" in actions
    assert "application.submission_unconfirmed" in actions
    assert "application.status_changed" in actions
    for log in logs:
        assert "s@example.com" not in json.dumps(log.metadata_)
        assert "Alex" not in json.dumps(log.metadata_)
    session.close()


def test_expired_approval_can_be_replaced_and_is_audited(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    app = _api(tmp_path, user, factory)
    with TestClient(app) as client:
        first = client.post(f"/applications/{application_id}/versions/{version_id}/approve")
        assert first.status_code == 200
        first_id = first.json()["approval_id"]

    session = factory()
    old = session.get(ApplicationApproval, uuid.UUID(first_id))
    assert old is not None
    old.created_at = datetime.now(UTC) - timedelta(hours=25)
    old.expires_at = datetime.now(UTC) - timedelta(hours=1)
    session.commit()
    session.close()

    with TestClient(app) as client:
        second = client.post(f"/applications/{application_id}/versions/{version_id}/approve")
        assert second.status_code == 200
        second_body = second.json()
        assert second_body["approval_id"] != first_id
        submitted_old = client.post(
            f"/applications/{application_id}/submit",
            json={"version_id": str(version_id), "approval_id": first_id},
        )
        assert submitted_old.status_code == 409
        assert submitted_old.json()["code"] == "approval_voided"
        submitted = client.post(
            f"/applications/{application_id}/submit",
            json={
                "version_id": str(version_id),
                "approval_id": second_body["approval_id"],
            },
        )
        assert submitted.status_code == 200

    session = factory()
    old = session.get(ApplicationApproval, uuid.UUID(first_id))
    assert old is not None
    assert old.voided_at is not None
    assert old.void_reason == "expired"
    void_logs = [
        log
        for log in session.scalars(
            select(AuditLog).where(AuditLog.action == "application.approval_voided")
        )
        if log.metadata_.get("approval_id") == first_id
    ]
    assert len(void_logs) == 1
    assert void_logs[0].metadata_["reason_code"] == "expired"
    session.close()


def test_new_version_voids_live_approval_and_blocks_submit(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    app = _api(tmp_path, user, factory)
    with TestClient(app) as client:
        approved = client.post(f"/applications/{application_id}/versions/{version_id}/approve")
        assert approved.status_code == 200
        approval_id = approved.json()["approval_id"]

    session = factory()
    PreparationService(session).snapshot(application_id=application_id)
    session.commit()
    session.close()

    with TestClient(app) as client:
        resp = client.post(
            f"/applications/{application_id}/submit",
            json={"version_id": str(version_id), "approval_id": approval_id},
        )
        assert resp.status_code == 409
        assert resp.json()["code"] == "approval_voided"

    session = factory()
    approval = session.scalar(
        select(ApplicationApproval).where(ApplicationApproval.id == uuid.UUID(approval_id))
    )
    assert approval is not None
    assert approval.voided_at is not None
    assert approval.void_reason == "superseded_by_new_version"
    voided = list(
        session.scalars(select(AuditLog).where(AuditLog.action == "application.approval_voided"))
    )
    assert len(voided) == 1
    assert voided[0].metadata_["approval_id"] == approval_id
    session.close()


def test_review_is_admin_only_and_audited(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    app = _api(tmp_path, user, factory)
    with TestClient(app) as client:
        approval_id = client.post(
            f"/applications/{application_id}/versions/{version_id}/approve"
        ).json()["approval_id"]
        submitted = client.post(
            f"/applications/{application_id}/submit",
            json={"version_id": str(version_id), "approval_id": approval_id},
        )
        assert submitted.status_code == 200
        forbidden = client.post(
            f"/applications/{application_id}/review", json={"target": "under_review"}
        )
        assert forbidden.status_code == 403
        assert forbidden.json()["code"] == "forbidden_role"

    session = factory()
    admin = _user(session, "admin@example.com", ("admin",))
    session.commit()
    session.close()

    admin_app = _api(tmp_path, admin, factory, roles=("admin",))
    with TestClient(admin_app) as client:
        invalid = client.post(
            f"/applications/{application_id}/review", json={"target": "discovered"}
        )
        assert invalid.status_code == 422
        reviewed = client.post(
            f"/applications/{application_id}/review", json={"target": "under_review"}
        )
        assert reviewed.status_code == 200
        assert reviewed.json()["status"] == "under_review"

    session = factory()
    review_logs = list(
        session.scalars(
            select(AuditLog).where(
                AuditLog.action == "application.status_changed",
                AuditLog.actor_type == "admin",
            )
        )
    )
    assert len(review_logs) == 1
    assert review_logs[0].actor_id == admin
    assert review_logs[0].metadata_["from"] == "submission_unconfirmed"
    assert review_logs[0].metadata_["to"] == "under_review"
    session.close()


def test_stale_session_second_submit_is_rejected_and_one_record_written(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    session = factory()
    service = ApprovalService(session)
    approval = service.request_approval(
        application_id=application_id, version_id=version_id, user_id=user
    )
    session.commit()
    session.close()
    approval_id = uuid.UUID(str(approval["approval_id"]))

    stale_session = factory()
    stale_application = stale_session.scalar(
        select(Application).where(Application.id == application_id)
    )
    assert stale_application is not None
    assert stale_application.status == "awaiting_approval"
    stale_approval = stale_session.get(ApplicationApproval, approval_id)
    assert stale_approval is not None
    assert stale_approval.consumed_at is None

    first_session = factory()
    first_service = ApprovalService(first_session)
    first = first_service.submit(
        application_id=application_id,
        version_id=version_id,
        approval_id=approval_id,
        user_id=user,
    )
    assert first["status"] == "submission_unconfirmed"
    first_session.commit()
    first_session.close()

    stale_service = ApprovalService(stale_session)
    with pytest.raises(ProblemException) as exc_info:
        stale_service.submit(
            application_id=application_id,
            version_id=version_id,
            approval_id=approval_id,
            user_id=user,
        )
    assert exc_info.value.status == 409
    assert exc_info.value.code == "approval_already_used"
    stale_session.close()

    check = factory()
    records = list(check.scalars(select(SubmissionRecord)))
    assert len(records) == 1
    check.close()


def test_submission_confirmation_adapter_confirmed_and_unconfirmed(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    session = factory()
    service = ApprovalService(session)
    approval = service.request_approval(
        application_id=application_id, version_id=version_id, user_id=user
    )
    session.commit()

    def failing_adapter(_version_id: uuid.UUID, _approval_id: uuid.UUID) -> dict[str, object]:
        raise TimeoutError("portal timeout")

    unconfirmed = service.submit(
        application_id=application_id,
        version_id=version_id,
        approval_id=uuid.UUID(str(approval["approval_id"])),
        user_id=user,
        confirm_adapter=failing_adapter,
    )
    assert unconfirmed["status"] == "submission_unconfirmed"
    assert unconfirmed["submission_state"] == "unconfirmed"
    session.commit()
    session.close()

    # Separate application with a real confirmed adapter result.
    confirmed_dir = tmp_path / "confirmed"
    confirmed_dir.mkdir()
    factory2, application_id2, version_id2, user2 = _setup(confirmed_dir)
    session2 = factory2()
    service2 = ApprovalService(session2)
    approval2 = service2.request_approval(
        application_id=application_id2, version_id=version_id2, user_id=user2
    )
    session2.commit()
    confirmed = service2.submit(
        application_id=application_id2,
        version_id=version_id2,
        approval_id=uuid.UUID(str(approval2["approval_id"])),
        user_id=user2,
        confirm_adapter=lambda _v, _a: {"confirmed": True, "reference": "REF-123"},
    )
    assert confirmed["status"] == "submitted"
    assert confirmed["submission_state"] == "confirmed"
    assert confirmed["reference"] == "REF-123"
    session2.commit()
    actions = [log.action for log in session2.scalars(select(AuditLog))]
    assert "application.submission_confirmed" in actions
    session2.close()


def test_approval_endpoints_require_csrf(tmp_path: Path) -> None:
    factory, application_id, version_id, user = _setup(tmp_path)
    app = _api(tmp_path, user, factory, override_csrf=False)
    with TestClient(app) as client:
        approve = client.post(f"/applications/{application_id}/versions/{version_id}/approve")
        assert approve.status_code == 401
        submit = client.post(
            f"/applications/{application_id}/submit",
            json={"version_id": str(version_id), "approval_id": str(uuid.uuid4())},
        )
        assert submit.status_code == 401
    admin_app = _api(tmp_path, user, factory, roles=("admin",), override_csrf=False)
    with TestClient(admin_app) as client:
        review = client.post(
            f"/applications/{application_id}/review", json={"target": "under_review"}
        )
        assert review.status_code == 401
