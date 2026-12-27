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
from typing import cast

from sqlalchemy import select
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

APPROVAL_TTL = timedelta(hours=24)


def _opt_str(value: object) -> str | None:
    return value if isinstance(value, str) else None


class ApprovalService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _get_application(self, application_id: uuid.UUID, user_id: uuid.UUID) -> Application:
        application = self._session.scalar(
            select(Application).where(
                Application.id == application_id, Application.user_id == user_id
            )
        )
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

    def _live_approval(self, version: ApplicationVersion) -> ApplicationApproval | None:
        now = datetime.now(UTC)
        return self._session.scalar(
            select(ApplicationApproval).where(
                ApplicationApproval.version_id == version.id,
                ApplicationApproval.consumed_at.is_(None),
                ApplicationApproval.voided_at.is_(None),
                ApplicationApproval.expires_at > now,
            )
        )

    def request_approval(
        self, *, application_id: uuid.UUID, version_id: uuid.UUID, user_id: uuid.UUID
    ) -> dict[str, object]:
        """Create (or return the live) approval for an exact version."""
        application = self._get_application(application_id, user_id)
        version = self._get_version(version_id, user_id)
        if version.application_id != application_id:
            raise ProblemException(
                404, "version_not_found", "Version does not belong to this application."
            )

        live = self._live_approval(version)
        if live is not None:
            return self._approval_payload(live)

        approval = ApplicationApproval(
            version_id=version.id,
            user_id=user_id,
            hash=version.hash,
            expires_at=datetime.now(UTC) + APPROVAL_TTL,
        )
        self._session.add(approval)
        self._session.flush()
        # Move the application to awaiting_approval when it is ready.
        if application.status == "missing_information":
            application.status = transition("missing_information", "ready_for_review")
        if application.status == "ready_for_review":
            application.status = transition("ready_for_review", "awaiting_approval")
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
                select(ApplicationApproval).where(
                    ApplicationApproval.user_id == user_id,
                    ApplicationApproval.consumed_at.is_(None),
                    ApplicationApproval.voided_at.is_(None),
                )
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
        application = self._get_application(application_id, user_id)
        version = self._get_version(version_id, user_id)
        if version.application_id != application_id:
            raise ProblemException(
                404, "version_not_found", "Version does not belong to this application."
            )

        approval = self._session.get(ApplicationApproval, approval_id)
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

        # Consume the approval exactly once.
        approval.consumed_at = now
        record = SubmissionRecord(
            approval_id=approval.id,
            user_id=user_id,
            state="unconfirmed",
        )
        self._session.add(record)
        self._session.flush()

        if confirm_adapter is not None:
            try:
                result = confirm_adapter(version_id, approval_id)
                record.state = "confirmed" if result.get("confirmed") else "unconfirmed"
                record.reference = _opt_str(result.get("reference"))
                record.receipt_key = _opt_str(result.get("receipt_key"))
            except Exception:
                record.state = "unconfirmed"

        # Advance the application; unconfirmed stays recoverable.
        if record.state == "confirmed":
            application.status = transition("awaiting_approval", "submitted")
        else:
            application.status = transition("awaiting_approval", "submission_unconfirmed")
        self._session.flush()
        return {
            "application_id": str(application.id),
            "status": application.status,
            "submission_state": record.state,
            "reference": record.reference,
        }

    def review(
        self, *, application_id: uuid.UUID, user_id: uuid.UUID, target: ApplicationStatus
    ) -> dict[str, object]:
        """Advance an application's status (e.g. under_review/accepted/rejected) if legal."""
        application = self._get_application(application_id, user_id)
        try:
            application.status = transition(cast(ApplicationStatus, application.status), target)
        except Exception as exc:
            raise ProblemException(409, "illegal_transition", str(exc)) from exc
        self._session.flush()
        return {
            "application_id": str(application.id),
            "status": application.status,
        }