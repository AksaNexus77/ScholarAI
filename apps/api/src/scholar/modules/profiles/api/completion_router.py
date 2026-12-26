"""Profile completion HTTP routes."""

from __future__ import annotations

from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.identity.public import CurrentUser, get_current_user
from scholar.modules.profiles.api.completion_schemas import (
    ProfileCompletionResponse,
    SectionCompletionResponse,
)
from scholar.modules.profiles.application.completion_service import (
    CompletionDTO,
    CompletionService,
)

router = APIRouter(prefix="/me/profile-completion", tags=["profiles"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]


def _completion_service(request: Request) -> CompletionService:
    return cast(CompletionService, request.app.state.completion_service)


def _response(completion: CompletionDTO) -> ProfileCompletionResponse:
    return ProfileCompletionResponse(
        overall_percentage=completion.overall_percentage,
        ready_for_discovery=completion.ready_for_discovery,
        sections=tuple(
            SectionCompletionResponse.model_validate(section) for section in completion.sections
        ),
    )


@router.get("")
async def get_profile_completion(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> ProfileCompletionResponse:
    """Calculate completion from persisted profile data."""
    completion = _completion_service(request).calculate(
        session,
        user_id=current_user.id,
    )
    return _response(completion)
