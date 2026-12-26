"""Student profile HTTP routes."""

from __future__ import annotations

from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.identity.public import (
    CurrentUser,
    get_current_user,
    require_csrf,
)
from scholar.modules.profiles.api.schemas import (
    ContactInfo,
    PrivacySettings,
    ProfileCompletionResponse,
    ProfilePayload,
    ProfileResponse,
)
from scholar.modules.profiles.application.service import ProfileDTO, ProfileService

router = APIRouter(prefix="/me/profile", tags=["profiles"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _profile_service(request: Request) -> ProfileService:
    return cast(ProfileService, request.app.state.profile_service)


def _profile_response(profile: ProfileDTO) -> ProfileResponse:
    contact = ContactInfo.model_validate(profile.contact) if profile.contact is not None else None
    privacy = PrivacySettings.model_validate(profile.privacy_settings)
    return ProfileResponse(
        id=profile.id,
        user_id=profile.user_id,
        name=profile.name,
        nationality=profile.nationality,
        country=profile.country,
        contact=contact,
        dob=profile.dob,
        address=profile.address,
        educational_goals=profile.educational_goals,
        privacy_settings=privacy,
        completion=ProfileCompletionResponse(
            percentage=profile.completion.percentage,
            complete=profile.completion.complete,
            missing_fields=profile.completion.missing_fields,
            optional_missing_fields=profile.completion.optional_missing_fields,
        ),
    )


@router.post("", status_code=201)
async def create_profile(
    request: Request,
    payload: ProfilePayload,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> ProfileResponse:
    """Create the current student's profile."""
    values = payload.model_dump(exclude_unset=True)
    profile = _profile_service(request).create(
        session,
        user_id=current_user.id,
        values=values,
    )
    session.commit()
    return _profile_response(profile)


@router.get("")
async def get_profile(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> ProfileResponse:
    """Get the current student's profile."""
    profile = _profile_service(request).get(
        session,
        user_id=current_user.id,
    )
    return _profile_response(profile)


@router.patch("")
async def update_profile(
    request: Request,
    payload: ProfilePayload,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> ProfileResponse:
    """Update explicit profile fields."""
    changes = payload.model_dump(exclude_unset=True)
    profile = _profile_service(request).update(
        session,
        user_id=current_user.id,
        changes=changes,
    )
    session.commit()
    return _profile_response(profile)
