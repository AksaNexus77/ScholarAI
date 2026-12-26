"""Professional record HTTP routes."""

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
from scholar.modules.profiles.api.professional_schemas import (
    ExperienceListResponse,
    ExperiencePayload,
    ExperienceResponse,
    ExperienceUpdatePayload,
    SkillListResponse,
    SkillPayload,
    SkillResponse,
)
from scholar.modules.profiles.application.professional_service import (
    ExperienceDTO,
    ProfessionalRecordService,
    SkillDTO,
)

router = APIRouter(tags=["profiles"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _professional_service(request: Request) -> ProfessionalRecordService:
    return cast(
        ProfessionalRecordService,
        request.app.state.professional_service,
    )


def _experience_response(record: ExperienceDTO) -> ExperienceResponse:
    return ExperienceResponse(
        id=record.id,
        user_id=record.user_id,
        kind=record.kind,
        title=record.title,
        organisation=record.organisation,
        start_date=record.start_date,
        end_date=record.end_date,
        detail=record.detail,
        responsibilities=record.responsibilities,
        achievements=record.achievements,
        document_id=record.document_id,
    )


def _skill_response(skill: SkillDTO) -> SkillResponse:
    return SkillResponse(
        id=skill.id,
        user_id=skill.user_id,
        name=skill.name,
    )


@router.get("/me/experiences")
async def list_experiences(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> ExperienceListResponse:
    """List current student's experiences."""
    records = _professional_service(request).list_experiences(
        session,
        user_id=current_user.id,
    )
    return ExperienceListResponse(items=[_experience_response(record) for record in records])


@router.post("/me/experiences", status_code=201)
async def create_experience(
    request: Request,
    payload: ExperiencePayload,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> ExperienceResponse:
    """Create an experience."""
    record = _professional_service(request).create_experience(
        session,
        user_id=current_user.id,
        values=payload.model_dump(),
    )
    session.commit()
    return _experience_response(record)


@router.patch("/me/experiences/{experience_id}")
async def update_experience(
    request: Request,
    experience_id: UUID,
    payload: ExperienceUpdatePayload,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> ExperienceResponse:
    """Update one owner-scoped experience."""
    record = _professional_service(request).update_experience(
        session,
        user_id=current_user.id,
        experience_id=experience_id,
        changes=payload.model_dump(exclude_unset=True),
    )
    session.commit()
    return _experience_response(record)


@router.delete("/me/experiences/{experience_id}", status_code=204)
async def delete_experience(
    request: Request,
    experience_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> None:
    """Delete one owner-scoped experience."""
    _professional_service(request).delete_experience(
        session,
        user_id=current_user.id,
        experience_id=experience_id,
    )
    session.commit()


@router.get("/me/skills")
async def list_skills(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> SkillListResponse:
    """List current student's skills."""
    skills = _professional_service(request).list_skills(
        session,
        user_id=current_user.id,
    )
    return SkillListResponse(items=[_skill_response(skill) for skill in skills])


@router.post("/me/skills", status_code=201)
async def create_skill(
    request: Request,
    payload: SkillPayload,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> SkillResponse:
    """Create a skill."""
    skill = _professional_service(request).create_skill(
        session,
        user_id=current_user.id,
        name=payload.name,
    )
    session.commit()
    return _skill_response(skill)


@router.delete("/me/skills/{skill_id}", status_code=204)
async def delete_skill(
    request: Request,
    skill_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> None:
    """Delete one owner-scoped skill."""
    _professional_service(request).delete_skill(
        session,
        user_id=current_user.id,
        skill_id=skill_id,
    )
    session.commit()
