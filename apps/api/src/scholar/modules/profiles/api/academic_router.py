"""Academic-record HTTP routes."""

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
from scholar.modules.profiles.api.academic_schemas import (
    AcademicRecordListResponse,
    AcademicRecordPayload,
    AcademicRecordResponse,
    AcademicRecordUpdatePayload,
)
from scholar.modules.profiles.application.academic_service import (
    AcademicRecordDTO,
    AcademicRecordService,
)

router = APIRouter(prefix="/me/academic-records", tags=["profiles"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _academic_service(request: Request) -> AcademicRecordService:
    return cast(AcademicRecordService, request.app.state.academic_service)


def _record_response(record: AcademicRecordDTO) -> AcademicRecordResponse:
    return AcademicRecordResponse(
        id=record.id,
        user_id=record.user_id,
        level=record.level,
        qualification=record.qualification,
        institution=record.institution,
        department=record.department,
        major=record.major,
        grade=record.grade,
        scale=record.scale,
        grading_system=record.grading_system,
        grade_label=record.grade_label,
        year=record.year,
        start_date=record.start_date,
        end_date=record.end_date,
        graduation_status=record.graduation_status,
        achievements=record.achievements,
        is_current=record.is_current,
    )


@router.get("")
async def list_records(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> AcademicRecordListResponse:
    """List the current student's academic records."""
    records = _academic_service(request).list(
        session,
        user_id=current_user.id,
    )
    return AcademicRecordListResponse(items=[_record_response(record) for record in records])


@router.post("", status_code=201)
async def create_record(
    request: Request,
    payload: AcademicRecordPayload,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> AcademicRecordResponse:
    """Create an academic record."""
    record = _academic_service(request).create(
        session,
        user_id=current_user.id,
        values=payload.model_dump(),
    )
    session.commit()
    return _record_response(record)


@router.patch("/{record_id}")
async def update_record(
    request: Request,
    record_id: UUID,
    payload: AcademicRecordUpdatePayload,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> AcademicRecordResponse:
    """Update one owner-scoped academic record."""
    record = _academic_service(request).update(
        session,
        user_id=current_user.id,
        record_id=record_id,
        changes=payload.model_dump(exclude_unset=True),
    )
    session.commit()
    return _record_response(record)


@router.delete("/{record_id}", status_code=204)
async def delete_record(
    request: Request,
    record_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> None:
    """Delete one owner-scoped academic record."""
    _academic_service(request).delete(
        session,
        user_id=current_user.id,
        record_id=record_id,
    )
    session.commit()
