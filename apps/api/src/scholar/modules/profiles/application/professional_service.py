"""Professional record use cases."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.profiles.infrastructure.models import Experience, Skill
from scholar.modules.profiles.infrastructure.professional_repository import (
    ProfessionalRecordRepository,
)

KINDS = (
    "work",
    "internship",
    "project",
    "leadership",
    "volunteer",
    "publication",
    "award",
    "other",
)


@dataclass(frozen=True)
class ExperienceDTO:
    """Professional experience response."""

    id: uuid.UUID
    user_id: uuid.UUID
    kind: str
    title: str
    organisation: str | None
    start_date: date | None
    end_date: date | None
    detail: str | None
    responsibilities: list[str]
    achievements: list[str]
    document_id: uuid.UUID | None


@dataclass(frozen=True)
class SkillDTO:
    """Student skill response."""

    id: uuid.UUID
    user_id: uuid.UUID
    name: str


class ProfessionalRecordService:
    """Validate and coordinate professional records."""

    def __init__(self, repository: ProfessionalRecordRepository) -> None:
        self._repository = repository

    def list_experiences(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[ExperienceDTO]:
        """List experiences."""
        return [
            self._experience_dto(record)
            for record in self._repository.list_experiences(session, user_id=user_id)
        ]

    def create_experience(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        values: dict[str, object],
    ) -> ExperienceDTO:
        """Create and validate an experience."""
        self._validate(values)
        record = self._repository.create_experience(
            session,
            user_id=user_id,
            values=values,
        )
        return self._experience_dto(record)

    def update_experience(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        experience_id: uuid.UUID,
        changes: dict[str, object],
    ) -> ExperienceDTO:
        """Update one owner-scoped experience."""
        record = self._repository.get_experience(
            session,
            user_id=user_id,
            experience_id=experience_id,
        )
        if record is None:
            raise ProblemException(
                404,
                "experience_not_found",
                "The requested experience was not found.",
            )
        merged: dict[str, object] = {
            "kind": record.kind,
            "title": record.title,
            "organisation": record.organisation,
            "start_date": record.start_date,
            "end_date": record.end_date,
            "detail": record.detail,
            "responsibilities": record.responsibilities,
            "achievements": record.achievements,
            "document_id": record.document_id,
        }
        merged.update(changes)
        self._validate(merged)
        updated = self._repository.update_experience(
            session,
            experience=record,
            changes=changes,
        )
        return self._experience_dto(updated)

    def delete_experience(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        experience_id: uuid.UUID,
    ) -> None:
        """Delete one owner-scoped experience."""
        if not self._repository.delete_experience(
            session,
            user_id=user_id,
            experience_id=experience_id,
        ):
            raise ProblemException(
                404,
                "experience_not_found",
                "The requested experience was not found.",
            )

    def list_skills(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[SkillDTO]:
        """List skills."""
        return [
            self._skill_dto(skill)
            for skill in self._repository.list_skills(session, user_id=user_id)
        ]

    def create_skill(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        name: str,
    ) -> SkillDTO:
        """Create one skill."""
        normalized = name.strip()
        if not normalized:
            raise ProblemException(
                422,
                "invalid_skill",
                "Skill name must not be blank.",
            )
        skill = self._repository.create_skill(
            session,
            user_id=user_id,
            name=normalized,
        )
        return self._skill_dto(skill)

    def delete_skill(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        skill_id: uuid.UUID,
    ) -> None:
        """Delete one owner-scoped skill."""
        if not self._repository.delete_skill(
            session,
            user_id=user_id,
            skill_id=skill_id,
        ):
            raise ProblemException(
                404,
                "skill_not_found",
                "The requested skill was not found.",
            )

    def _validate(self, values: dict[str, object]) -> None:
        kind = values.get("kind")
        title = values.get("title")
        if kind not in KINDS:
            raise ProblemException(
                422,
                "invalid_experience_kind",
                "The experience kind is invalid.",
            )
        if not isinstance(title, str) or not title.strip():
            raise ProblemException(
                422,
                "invalid_experience_title",
                "Experience title must not be blank.",
            )
        start_date = values.get("start_date")
        end_date = values.get("end_date")
        if (
            start_date is not None
            and end_date is not None
            and date.fromisoformat(str(end_date)) < date.fromisoformat(str(start_date))
        ):
            raise ProblemException(
                422,
                "invalid_experience_dates",
                "End date cannot precede start date.",
            )

    def _experience_dto(self, record: Experience) -> ExperienceDTO:
        return ExperienceDTO(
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

    def _skill_dto(self, skill: Skill) -> SkillDTO:
        return SkillDTO(
            id=skill.id,
            user_id=skill.user_id,
            name=skill.name,
        )
