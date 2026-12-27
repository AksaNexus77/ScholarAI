"""Application approval and submission routes (Model 17).

Submission is impossible without an explicit approval bound to the exact
version. Material changes void prior approvals. Without a real confirmation
adapter the submission is recorded as unconfirmed and never claimed as
successful.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.applications.api.approval_schemas import (
    ApplicationStatusResponse,
    ApprovalResponse,
    ReviewRequest,
    SubmitRequest,
    SubmitResponse,
)
from scholar.modules.applications.application.approval_service import ApprovalService
from scholar.modules.applications.infrastructure.models import Application
from scholar.modules.identity.public import CurrentUser, get_current_user

router = APIRouter(tags=["applications"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]


def _approval(session: Session) -> ApprovalService:
    return ApprovalService(session)


def _get_application(session: Session, application_id: UUID, user_id: UUID) -> Application:
    application = session.scalar(
        select(Application).where(Application.id == application_id, Application.user_id == user_id)
    )
    if application is None:
        from scholar.core.errors import ProblemException

        raise ProblemException(404, "application_not_found", "Application not found.")
    return application


@router.post("/{application_id}/versions/{version_id}/approve", response_model=ApprovalResponse)
async def approve_version(
    application_id: UUID,
    version_id: UUID,
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> ApprovalResponse:
    """Create or return the live approval for an exact version."""
    result = _approval(session).request_approval(
        application_id=application_id, version_id=version_id, user_id=current_user.id
    )
    session.commit()
    return ApprovalResponse(**result)


@router.post("/{application_id}/submit", response_model=SubmitResponse)
async def submit_application(
    application_id: UUID,
    payload: SubmitRequest,
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> SubmitResponse:
    """Submit with the explicit approval for the exact version."""
    result = _approval(session).submit(
        application_id=application_id,
        version_id=payload.version_id,
        approval_id=payload.approval_id,
        user_id=current_user.id,
    )
    session.commit()
    return SubmitResponse(**result)


@router.post("/{application_id}/review", response_model=ApplicationStatusResponse)
async def review_application(
    application_id: UUID,
    payload: ReviewRequest,
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> ApplicationStatusResponse:
    """Advance the application status (e.g. under_review/accepted/rejected)."""
    result = _approval(session).review(
        application_id=application_id, user_id=current_user.id, target=payload.target
    )
    session.commit()
    return ApplicationStatusResponse(**result)


@router.get("/{application_id}", response_model=ApplicationStatusResponse)
async def get_application(
    application_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> ApplicationStatusResponse:
    """Return an application's status (owner only)."""
    application = _get_application(session, application_id, current_user.id)
    return ApplicationStatusResponse(application_id=application.id, status=application.status)