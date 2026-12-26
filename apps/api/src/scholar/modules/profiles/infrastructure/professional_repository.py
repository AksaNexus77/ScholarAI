"""Persistence repository for professional records and skills."""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from scholar.modules.profiles.infrastructure.models import Experience, Skill


class ProfessionalRecordRepository:
    """Owner-scoped experience and skill persistence."""

    def list_experiences(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[Experience]:
        """List one student's experiences."""
        statement = (
            select(Experience)
            .where(Experience.user_id == user_id)
            .order_by(Experience.start_date, Experience.created_at)
        )
        return list(session.scalars(statement))

    def get_experience(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        experience_id: uuid.UUID,
    ) -> Experience | None:
        """Get one owner-scoped experience."""
        statement = select(Experience).where(
            Experience.id == experience_id,
            Experience.user_id == user_id,
        )
        return session.scalars(statement).first()

    def create_experience(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        values: dict[str, object],
    ) -> Experience:
        """Create one experience."""
        experience = Experience(
            user_id=user_id,
            kind=self._str(values, "kind") or "other",
            title=self._str(values, "title") or "",
            organisation=self._str(values, "organisation"),
            start_date=self._date(values, "start_date"),
            end_date=self._date(values, "end_date"),
            detail=self._str(values, "detail"),
            responsibilities=self._list(values, "responsibilities"),
            achievements=self._list(values, "achievements"),
            document_id=self._uuid(values, "document_id"),
        )
        session.add(experience)
        session.flush()
        return experience

    def update_experience(
        self,
        session: Session,
        *,
        experience: Experience,
        changes: dict[str, object],
    ) -> Experience:
        """Apply explicit experience changes."""
        fields = {
            "kind",
            "title",
            "organisation",
            "start_date",
            "end_date",
            "detail",
            "responsibilities",
            "achievements",
            "document_id",
        }
        for field in fields:
            if field not in changes:
                continue
            value = changes[field]
            if field in {"start_date", "end_date"}:
                value = date.fromisoformat(str(value)) if value is not None else None
            elif field in {"responsibilities", "achievements"}:
                value = value if isinstance(value, list) else []
            elif field == "document_id":
                value = uuid.UUID(str(value)) if value is not None else None
            setattr(experience, field, value)
        session.flush()
        return experience

    def delete_experience(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        experience_id: uuid.UUID,
    ) -> bool:
        """Delete one owner-scoped experience."""
        result = session.execute(
            delete(Experience).where(
                Experience.id == experience_id,
                Experience.user_id == user_id,
            )
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]

    def list_skills(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[Skill]:
        """List one student's skills."""
        statement = (
            select(Skill)
            .where(Skill.user_id == user_id)
            .order_by(Skill.name)
        )
        return list(session.scalars(statement))

    def create_skill(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        name: str,
    ) -> Skill:
        """Create one skill."""
        skill = Skill(user_id=user_id, name=name)
        session.add(skill)
        session.flush()
        return skill

    def delete_skill(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        skill_id: uuid.UUID,
    ) -> bool:
        """Delete one owner-scoped skill."""
        result = session.execute(
            delete(Skill).where(
                Skill.id == skill_id,
                Skill.user_id == user_id,
            )
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]

    def _str(self, values: dict[str, object], key: str) -> str | None:
        value = values.get(key)
        return value if isinstance(value, str) else None

    def _date(self, values: dict[str, object], key: str) -> date | None:
        value = values.get(key)
        return date.fromisoformat(str(value)) if value is not None else None

    def _list(self, values: dict[str, object], key: str) -> list[str]:
        value = values.get(key)
        return value if isinstance(value, list) else []

    def _uuid(self, values: dict[str, object], key: str) -> uuid.UUID | None:
        value = values.get(key)
        return uuid.UUID(str(value)) if value is not None else None
