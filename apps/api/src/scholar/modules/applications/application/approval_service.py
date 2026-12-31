"""Application approval and submission use cases (Model 17).

Submission is only possible with a valid, unconsumed, unexpired approval bound
to the exact version. A new version voids prior approvals (material change).
Confirmation comes only from a real adapter; without one the record is
``unconfirmed`` and the platform never claims success.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.applications.domain.approval import (
    ApplicationStatus,
    transition,
)
from scholar.modules.applications.infrastructure.models import (
    Application,
    ApplicationApproval,
    ApplicationVersion,
    SubmissionRecord,
)
from scholar.modules.audit.public import record_audit_event

APPROVAL_TTL = timedelta(hours=24)
ELIGIBLE_APPROVAL_STATUSES = frozenset({"ready_for_review", "awaiting_approval"})
REVIEW_TARGETS = frozenset({"under_review", "accepted", "rejected"})


def _opt_str(value: object) -> str | None:
    return value if isinstance(value, str) else None


class ApprovalService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _get_application(
        self, application_id: uuid.UUID, user_id: uuid.UUID, *, for_update: bool = False
    ) -> Application:
        statement = select(Application).where(
            Application.id == application_id, Application.user_id == user_id
        )
        if for_update:
            statement = statement.with_for_update()
        application = self._session.scalar(statement)
        if application is None:
            raise ProblemException(404, "application_not_found", "Application not found.")
        return application

    def _get_version(self, version_id: uuid.UUID, user_id: uuid.UUID) -> ApplicationVersion:
        version = self._session.scalar(
            select(ApplicationVersion).where(
                ApplicationVersion.id == version_id, ApplicationVersion.user_id == user_id
            )
        )
        if version is None:
            raise ProblemException(404, "version_not_found", "Application version not found.")
        return version

    def _open_approvals(self, version: ApplicationVersion) -> list[ApplicationApproval]:
        return list(
            self._session.scalars(
                select(ApplicationApproval)
                .where(
                    ApplicationApproval.version_id == version.id,
                    ApplicationApproval.consumed_at.is_(None),
                    ApplicationApproval.voided_at.is_(None),
                )
                .with_for_update()
            )
        )

    def _record_status_change(
        self,
        application: Application,
        *,
        previous: str,
        current: str,
        version_id: uuid.UUID | None,
        reason_code: str | None = None,
        actor_id: uuid.UUID | None = None,
        actor_type: str = "student",
    ) -> None:
        metadata: dict[str, object] = {"from": previous, "to": current}
        if reason_code is not None:
            metadata["reason_code"] = reason_code
        if version_id is not None:
            metadata["version_id"] = str(version_id)
        record_audit_event(
            self._session,
            actor_id=actor_id if actor_id is not None else application.user_id,
            actor_type=actor_type,
            action="application.status_changed",
            entity_type="application",
            entity_id=application.id,
            metadata=metadata,
        )

    def request_approval(
        self, *, application_id: uuid.UUID, version_id: uuid.UUID, user_id: uuid.UUID
    ) -> dict[str, object]:
        """Create (or return the live) approval for the latest eligible version."""
        application = self._get_application(application_id, user_id, for_update=True)
        version = self._get_version(version_id, user_id)
        if version.application_id != application_id:
            raise ProblemException(
                404, "version_not_found", "Version does not belong to this application."
            )
        latest_number = self._session.scalar(
            select(func.max(ApplicationVersion.number)).where(
                ApplicationVersion.application_id == application_id
            )
        )
        if version.number != latest_number:
            raise ProblemException(
                409, "stale_version", "Only the latest application version can be approved."
            )
        if application.status not in ELIGIBLE_APPROVAL_STATUSES:
            raise ProblemException(
                409,
                "invalid_state",
                "Application must be ready for review before approval.",
            )

        now = datetime.now(UTC)
        open_approvals = self._open_approvals(version)
        for candidate in open_approvals:
            expires = self._aware(candidate.expires_at)
            if expires is not None and expires > now:
                return self._approval_payload(candidate)
        for expired in open_approvals:
            expired.voided_at = now
            expired.void_reason = "expired"
            record_audit_event(
                self._session,
                actor_id=user_id,
                actor_type="student",
                action="application.approval_voided",
                entity_type="application",
                entity_id=application_id,
                metadata={
                    "approval_id": str(expired.id),
                    "version_id": str(version.id),
                    "reason_code": "expired",
                },
            )

        approval = ApplicationApproval(
            version_id=version.id,
            user_id=user_id,
            hash=version.hash,
            expires_at=now + APPROVAL_TTL,
        )
        self._session.add(approval)
        self._session.flush()
        if application.status == "ready_for_review":
            previous = application.status
            application.status = transition("ready_for_review", "awaiting_approval")
            self._record_status_change(
                application,
                previous=previous,
                current=application.status,
                version_id=version.id,
                reason_code="approval_requested",
            )
        record_audit_event(
            self._session,
            actor_id=user_id,
            actor_type="student",
            action="application.approval_created",
            entity_type="application",
            entity_id=application.id,
            metadata={
                "approval_id": str(approval.id),
                "version_id": str(version.id),
                "hash": approval.hash,
                "expires_at": approval.expires_at.isoformat(),
            },
        )
        self._session.flush()
        return self._approval_payload(approval)

    def _approval_payload(self, approval: ApplicationApproval) -> dict[str, object]:
        return {
            "approval_id": str(approval.id),
            "version_id": str(approval.version_id),
            "hash": approval.hash,
            "expires_at": approval.expires_at.isoformat(),
        }

    def void_for_new_version(
        self,
        *,
        application_id: uuid.UUID,
        keep_version_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> int:
        """Void all live approvals not bound to the kept version (material change)."""
        now = datetime.now(UTC)
        live = list(
            self._session.scalars(
                select(ApplicationApproval)
                .where(
                    ApplicationApproval.user_id == user_id,
                    ApplicationApproval.consumed_at.is_(None),
                    ApplicationApproval.voided_at.is_(None),
                )
                .with_for_update()
            )
        )
        voided = 0
        for approval in live:
            version = self._session.get(ApplicationVersion, approval.version_id)
            if version is None or version.application_id != application_id:
                continue
            if version.id == keep_version_id:
                continue
            approval.voided_at = now
            approval.void_reason = "superseded_by_new_version"
            record_audit_event(
                self._session,
                actor_id=user_id,
                actor_type="student",
                action="application.approval_voided",
                entity_type="application",
                entity_id=application_id,
                metadata={
                    "approval_id": str(approval.id),
                    "version_id": str(approval.version_id),
                    "reason_code": "superseded_by_new_version",
                    "superseded_by_version_id": str(keep_version_id),
                },
            )
            voided += 1
        self._session.flush()
        return voided

    @staticmethod
    def _aware(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def submit(
        self,
        *,
        application_id: uuid.UUID,
        version_id: uuid.UUID,
        approval_id: uuid.UUID,
        user_id: uuid.UUID,
        confirm_adapter: Callable[[uuid.UUID, uuid.UUID], dict[str, object]] | None = None,
    ) -> dict[str, object]:
        """Submit only with a valid approval for the exact version."""
        application = self._get_application(application_id, user_id, for_update=True)
        version = self._get_version(version_id, user_id)
        if version.application_id != application_id:
            raise ProblemException(
                404, "version_not_found", "Version does not belong to this application."
            )

        approval = self._session.scalar(
            select(ApplicationApproval)
            .where(ApplicationApproval.id == approval_id)
            .with_for_update()
        )
        if approval is None or approval.user_id != user_id:
            raise ProblemException(403, "approval_denied", "Approval not found.")
        if approval.version_id != version.id or approval.hash != version.hash:
            raise ProblemException(
                409, "approval_version_mismatch", "Approval is not for this exact version."
            )
        if approval.consumed_at is not None:
            raise ProblemException(
                409, "approval_already_used", "This approval has already been used."
            )
        if approval.voided_at is not None:
            raise ProblemException(409, "approval_voided", "This approval has been voided.")
        now = datetime.now(UTC)
        expires = self._aware(approval.expires_at)
        if expires is not None and expires <= now:
            raise ProblemException(409, "approval_expired", "This approval has expired.")

        # The application must be awaiting approval for this version.
        if application.status != "awaiting_approval":
            raise ProblemException(409, "invalid_state", "Application is not awaiting approval.")

        # Atomically consume the approval exactly once (safe under concurrency).
        claimed = cast(
            CursorResult[Any],
            self._session.execute(
                update(ApplicationApproval)
                .where(
                    ApplicationApproval.id == approval.id,
                    ApplicationApproval.consumed_at.is_(None),
                    ApplicationApproval.voided_at.is_(None),
                    ApplicationApproval.expires_at > now,
                )
                .values(consumed_at=now)
                .execution_options(synchronize_session=False)
            ),
        )
        if claimed.rowcount != 1:
            self._session.refresh(approval)
            if approval.voided_at is not None:
                raise ProblemException(409, "approval_voided", "This approval has been voided.")
            if approval.consumed_at is not None:
                raise ProblemException(
                    409, "approval_already_used", "This approval has already been used."
                )
            raise ProblemException(409, "approval_expired", "This approval has expired.")
        approval.consumed_at = now
        record = SubmissionRecord(
            approval_id=approval.id,
            user_id=user_id,
            state="unconfirmed",
        )
        self._session.add(record)
        self._session.flush()
        record_audit_event(
            self._session,
            actor_id=user_id,
            actor_type="student",
            action="application.approval_consumed",
            entity_type="application",
            entity_id=application.id,
            metadata={
                "approval_id": str(approval.id),
                "version_id": str(version.id),
                "consumed_at": now.isoformat(),
            },
        )

        if confirm_adapter is not None:
            try:
                result = confirm_adapter(version_id, approval_id)
                record.state = "confirmed" if result.get("confirmed") is True else "unconfirmed"
                record.reference = _opt_str(result.get("reference"))
                record.receipt_key = _opt_str(result.get("receipt_key"))
            except Exception:
                record.state = "unconfirmed"

        # Advance the application; unconfirmed stays recoverable.
        previous = application.status
        if record.state == "confirmed":
            application.status = transition("awaiting_approval", "submitted")
        else:
            application.status = transition("awaiting_approval", "submission_unconfirmed")
        self._record_status_change(
            application,
            previous=previous,
            current=application.status,
            version_id=version.id,
            reason_code=record.state,
        )
        record_audit_event(
            self._session,
            actor_id=user_id,
            actor_type="student",
            action=(
                "application.submission_confirmed"
                if record.state == "confirmed"
                else "application.submission_unconfirmed"
            ),
            entity_type="application",
            entity_id=application.id,
            metadata={
                "submission_record_id": str(record.id),
                "approval_id": str(approval.id),
                "version_id": str(version.id),
                "reference": record.reference,
                "receipt_key_present": record.receipt_key is not None,
            },
        )
        self._session.flush()
        return {
            "application_id": str(application.id),
            "status": application.status,
            "submission_state": record.state,
            "reference": record.reference,
        }

    def review(
        self, *, application_id: uuid.UUID, actor_id: uuid.UUID, target: ApplicationStatus
    ) -> dict[str, object]:
        """Admin review: advance a student's application to a review outcome."""
        if target not in REVIEW_TARGETS:
            raise ProblemException(422, "invalid_review_target", "Review target is not recognised.")
        application = self._session.scalar(
            select(Application).where(Application.id == application_id).with_for_update()
        )
        if application is None:
            raise ProblemException(404, "application_not_found", "Application not found.")
        previous = application.status
        try:
            application.status = transition(cast(ApplicationStatus, previous), target)
        except Exception as exc:
            raise ProblemException(409, "illegal_transition", str(exc)) from exc
        self._record_status_change(
            application,
            previous=previous,
            current=application.status,
            version_id=None,
            reason_code="admin_review",
            actor_id=actor_id,
            actor_type="admin",
        )
        self._session.flush()
        return {
            "application_id": str(application.id),
            "status": application.status,
        }
