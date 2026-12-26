"""Persistence queries for profile completion."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.modules.profiles.infrastructure.models import (
    AcademicRecord,
    Experience,
    LanguageQualification,
    Skill,
    StudentProfile,
)


class CompletionRepository:
    """Read persisted profile section counts."""

    def profile(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> StudentProfile | None:
        """Get the current student's profile."""
        return session.scalars(
            select(StudentProfile).where(StudentProfile.user_id == user_id)
        ).first()

    def academic_count(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> int:
        """Count academic records."""
        return len(
            list(
                session.scalars(select(AcademicRecord.id).where(AcademicRecord.user_id == user_id))
            )
        )

    def professional_count(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> int:
        """Count experiences and skills."""
        experience_count = len(
            list(session.scalars(select(Experience.id).where(Experience.user_id == user_id)))
        )
        skill_count = len(list(session.scalars(select(Skill.id).where(Skill.user_id == user_id))))
        return experience_count + skill_count

    def language_count(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> int:
        """Count language qualifications."""
        return len(
            list(
                session.scalars(
                    select(LanguageQualification.id).where(LanguageQualification.user_id == user_id)
                )
            )
        )
