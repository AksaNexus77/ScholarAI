"""Student profile use cases."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.profiles.domain.profile import (
    ProfileCompletion,
    profile_completion,
)
from scholar.modules.profiles.infrastructure.models import StudentProfile
from scholar.modules.profiles.infrastructure.repository import ProfileRepository


@dataclass(frozen=True)
class ProfileDTO:
    """Profile response data independent of SQLAlchemy."""

    id: uuid.UUID
    user_id: uuid.UUID
    name: str | None
    nationality: str | None
    country: str | None
    contact: dict[str, object] | None
    dob: date | None
    address: str | None
    educational_goals: str | None
    privacy_settings: dict[str, object]
    completion: ProfileCompletion


class ProfileService:
    """Coordinate owner-scoped profile persistence."""

    def __init__(self, repository: ProfileRepository) -> None:
        self._repository = repository

    def create(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        values: dict[str, object],
    ) -> ProfileDTO:
        """Create a profile for a user."""
        if self._repository.get(session, user_id=user_id) is not None:
            raise ProblemException(
                409,
                "profile_already_exists",
                "A profile already exists for this account.",
            )
        profile = self._repository.create(
            session,
            user_id=user_id,
            name=self._string(values, "name"),
            nationality=self._string(values, "nationality"),
            residence=self._string(values, "country"),
            contact=self._object(values, "contact"),
            dob=self._date(values, "dob"),
            address=self._string(values, "address"),
            research_interests=self._string(values, "educational_goals"),
            privacy_settings=self._privacy(values),
        )
        return self._to_dto(profile)

    def get(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> ProfileDTO:
        """Get a profile for a user."""
        profile = self._repository.get(session, user_id=user_id)
        if profile is None:
            raise ProblemException(
                404,
                "profile_not_found",
                "The requested profile was not found.",
            )
        return self._to_dto(profile)

    def update(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        changes: dict[str, object],
    ) -> ProfileDTO:
        """Apply explicit profile changes."""
        profile = self._repository.get(session, user_id=user_id)
        if profile is None:
            raise ProblemException(
                404,
                "profile_not_found",
                "The requested profile was not found.",
            )
        mapped = self._map_changes(changes)
        updated = self._repository.update(
            session,
            profile=profile,
            changes=mapped,
        )
        return self._to_dto(updated)

    def _map_changes(self, changes: dict[str, object]) -> dict[str, object]:
        mapped: dict[str, object] = {}
        for key, value in changes.items():
            if key == "country":
                mapped["residence"] = value
            elif key == "educational_goals":
                mapped["research_interests"] = value
            elif key == "privacy_settings":
                mapped["privacy_settings"] = value or {}
            elif key == "contact":
                mapped["contact"] = value
            elif key in {"name", "nationality", "dob", "address"}:
                mapped[key] = value
        return mapped

    def _to_dto(self, profile: StudentProfile) -> ProfileDTO:
        completion = profile_completion(
            name=profile.name,
            nationality=profile.nationality,
            country=profile.residence,
            contact=profile.contact,
            dob=profile.dob,
            address=profile.address,
            educational_goals=profile.research_interests,
        )
        return ProfileDTO(
            id=profile.id,
            user_id=profile.user_id,
            name=profile.name,
            nationality=profile.nationality,
            country=profile.residence,
            contact=profile.contact,
            dob=profile.dob,
            address=profile.address,
            educational_goals=profile.research_interests,
            privacy_settings=profile.privacy_settings,
            completion=completion,
        )

    def _string(self, values: dict[str, object], key: str) -> str | None:
        value = values.get(key)
        return value if isinstance(value, str) else None

    def _object(
        self,
        values: dict[str, object],
        key: str,
    ) -> dict[str, object] | None:
        value = values.get(key)
        return value if isinstance(value, dict) else None

    def _date(self, values: dict[str, object], key: str) -> date | None:
        value = values.get(key)
        return value if isinstance(value, date) else None

    def _privacy(self, values: dict[str, object]) -> dict[str, object]:
        value = values.get("privacy_settings")
        return value if isinstance(value, dict) else {}
