"""Language qualification HTTP routes."""

from __future__ import annotations

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.identity.public import (
    CurrentUser,
    get_current_user,
    require_csrf,
)
from scholar.modules.profiles.api.language_schemas import (
    LanguageQualificationListResponse,
    LanguageQualificationPayload,
    LanguageQualificationResponse,
    LanguageQualificationUpdatePayload,
)
from scholar.modules.profiles.application.language_service import (
    LanguageQualificationDTO,
    LanguageQualificationService,
)

router = APIRouter(prefix="/me/languages", tags=["profiles"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _language_service(request: Request) -> LanguageQualificationService:
    return cast(
        LanguageQualificationService,
        request.app.state.language_service,
    )


def _response(record: LanguageQualificationDTO) -> LanguageQualificationResponse:
    return LanguageQualificationResponse(
        id=record.id,
        user_id=record.user_id,
        language=record.language,
        test=record.test,
        scores=record.scores,
        taken_on=record.taken_on,
        expires_on=record.expires_on,
        overall_score=record.overall_score,
        component_scores=record.component_scores,
        verification_status=record.verification_status,
        document_id=record.document_id,
    )


@router.get("")
async def list_qualifications(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> LanguageQualificationListResponse:
    """List current student's language qualifications."""
    records = _language_service(request).list(
        session,
        user_id=current_user.id,
    )
    return LanguageQualificationListResponse(items=[_response(record) for record in records])


@router.post("", status_code=201)
async def create_qualification(
    request: Request,
    payload: LanguageQualificationPayload,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> LanguageQualificationResponse:
    """Create a language qualification."""
    record = _language_service(request).create(
        session,
        user_id=current_user.id,
        values=payload.model_dump(),
    )
    session.commit()
    return _response(record)


@router.patch("/{qualification_id}")
async def update_qualification(
    request: Request,
    qualification_id: UUID,
    payload: LanguageQualificationUpdatePayload,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> LanguageQualificationResponse:
    """Update one owner-scoped language qualification."""
    record = _language_service(request).update(
        session,
        user_id=current_user.id,
        qualification_id=qualification_id,
        changes=payload.model_dump(exclude_unset=True),
    )
    session.commit()
    return _response(record)


@router.delete("/{qualification_id}", status_code=204)
async def delete_qualification(
    request: Request,
    qualification_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> None:
    """Delete one owner-scoped language qualification."""
    _language_service(request).delete(
        session,
        user_id=current_user.id,
        qualification_id=qualification_id,
    )
    session.commit()
