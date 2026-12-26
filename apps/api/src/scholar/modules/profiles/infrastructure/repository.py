"""SQLAlchemy persistence repository for student profiles."""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.modules.profiles.infrastructure.models import StudentProfile


class ProfileRepository:
    """Owner-scoped profile persistence."""

    def get(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> StudentProfile | None:
        """Get one profile for the specified owner."""
        statement = select(StudentProfile).where(StudentProfile.user_id == user_id)
        return session.scalars(statement).first()

    def create(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        name: str | None,
        nationality: str | None,
        residence: str | None,
        contact: dict[str, object] | None,
        dob: date | None,
        address: str | None,
        research_interests: str | None,
        privacy_settings: dict[str, object],
    ) -> StudentProfile:
        """Create one profile for an owner."""
        profile = StudentProfile(
            user_id=user_id,
            name=name,
            nationality=nationality,
            residence=residence,
            contact=contact,
            dob=dob,
            address=address,
            research_interests=research_interests,
            privacy_settings=privacy_settings,
        )
        session.add(profile)
        session.flush()
        return profile

    def update(
        self,
        session: Session,
        *,
        profile: StudentProfile,
        changes: dict[str, object],
    ) -> StudentProfile:
        """Apply explicit profile changes."""
        for field, value in changes.items():
            setattr(profile, field, value)
        session.flush()
        return profile
