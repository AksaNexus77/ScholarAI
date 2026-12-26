"""Academic field search and preference routes."""

from __future__ import annotations

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.identity.public import (
    CurrentUser,
    get_current_user,
    require_csrf,
)
from scholar.modules.profiles.api.field_schemas import (
    FieldListResponse,
    FieldResponse,
    PreferenceListResponse,
    PreferencePayload,
    PreferenceResponse,
)
from scholar.modules.profiles.application.fields_service import (
    AcademicFieldService,
    FieldDTO,
    PreferenceDTO,
)

router = APIRouter(tags=["fields"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _field_service(request: Request) -> AcademicFieldService:
    return cast(AcademicFieldService, request.app.state.field_service)


def _field_response(field: FieldDTO) -> FieldResponse:
    return FieldResponse(
        id=field.id,
        parent_id=field.parent_id,
        level=field.level,
        name=field.name,
    )


def _preference_response(preference: PreferenceDTO) -> PreferenceResponse:
    return PreferenceResponse(
        id=preference.id,
        field_id=preference.field_id,
        custom_text=preference.custom_text,
    )


@router.get("/fields")
async def search_fields(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    q: str | None = None,
    level: str | None = None,
    parent_id: UUID | None = None,
    cursor: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> FieldListResponse:
    """Search the shared academic-field taxonomy."""
    fields, total, next_cursor = _field_service(request).search(
        session,
        query=q,
        level=level,
        parent_id=parent_id,
        cursor=cursor,
        limit=limit,
    )
    return FieldListResponse(
        items=[_field_response(field) for field in fields],
        total=total,
        next_cursor=next_cursor,
    )


@router.get("/me/preferred-fields")
async def list_preferences(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> PreferenceListResponse:
    """List the current student's preferences."""
    preferences = _field_service(request).list_preferences(
        session,
        user_id=current_user.id,
    )
    return PreferenceListResponse(
        items=[_preference_response(preference) for preference in preferences]
    )


@router.put("/me/preferred-fields")
async def replace_preferences(
    request: Request,
    payload: PreferencePayload,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> PreferenceListResponse:
    """Atomically replace all current student's preferences."""
    preferences = _field_service(request).replace_preferences(
        session,
        user_id=current_user.id,
        field_ids=payload.fields,
        custom_texts=payload.custom_fields,
    )
    session.commit()
    return PreferenceListResponse(
        items=[_preference_response(preference) for preference in preferences]
    )
