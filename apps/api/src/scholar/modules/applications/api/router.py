"""Application preparation routes (Model 16).

Prepare (or refresh) an application: it creates an immutable version, derives a
checklist and document mapping from the cycle and the student's genuine data,
and produces drafts containing only stored profile information. Drafts always
carry their origin and must be reviewed by the student; nothing is submitted
here.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.applications.api.schemas import PrepareResponse, VersionResponse
from scholar.modules.applications.application.preparation_service import PreparationService
from scholar.modules.applications.infrastructure.models import Application
from scholar.modules.identity.public import (
    CurrentUser,
    get_current_user,
    require_csrf,
)

router = APIRouter(tags=["applications"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _preparation(session: Session) -> PreparationService:
    return PreparationService(session)


@router.post("/cycles/{cycle_id}/prepare", response_model=PrepareResponse)
async def prepare_application(
    cycle_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> PrepareResponse:
    """Prepare (or refresh) the student's application for a cycle."""
    result = _preparation(session).prepare(user_id=current_user.id, cycle_id=cycle_id)
    session.commit()
    return PrepareResponse(**result)


@router.get("/{application_id}/versions", response_model=list[VersionResponse])
async def list_versions(
    application_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> list[VersionResponse]:
    """List the immutable versions of one of the student's applications."""
    application = session.scalar(
        select(Application).where(
            Application.id == application_id, Application.user_id == current_user.id
        )
    )
    if application is None:
        from scholar.core.errors import ProblemException

        raise ProblemException(404, "application_not_found", "Application not found.")
    versions = PreparationService(session).versions(
        application_id=application_id, user_id=current_user.id
    )
    return [VersionResponse(**v) for v in versions]
