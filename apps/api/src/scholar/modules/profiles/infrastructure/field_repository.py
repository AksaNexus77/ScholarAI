"""Persistence repository for academic fields and preferences."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from scholar.modules.profiles.infrastructure.models import (
    AcademicField,
    PreferredField,
)


class AcademicFieldRepository:
    """Search taxonomy and replace student preferences atomically."""

    def search(
        self,
        session: Session,
        *,
        query: str | None,
        level: str | None,
        parent_id: uuid.UUID | None,
        offset: int,
        limit: int,
    ) -> tuple[list[AcademicField], int]:
        """Search fields and return a total count."""
        statement = select(AcademicField)
        count_statement = select(AcademicField.id)
        if query:
            statement = statement.where(AcademicField.name.ilike(f"%{query}%"))
            count_statement = count_statement.where(
                AcademicField.name.ilike(f"%{query}%")
            )
        if level:
            statement = statement.where(AcademicField.level == level)
            count_statement = count_statement.where(AcademicField.level == level)
        if parent_id is not None:
            statement = statement.where(AcademicField.parent_id == parent_id)
            count_statement = count_statement.where(
                AcademicField.parent_id == parent_id
            )
        total = len(list(session.scalars(count_statement)))
        rows = session.scalars(
            statement.order_by(AcademicField.name, AcademicField.id)
            .offset(offset)
            .limit(limit)
        )
        return list(rows), total

    def get_field(
        self,
        session: Session,
        field_id: uuid.UUID,
    ) -> AcademicField | None:
        """Return one taxonomy field."""
        return session.get(AcademicField, field_id)

    def list_preferences(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[PreferredField]:
        """List one student's preferences."""
        statement = (
            select(PreferredField)
            .where(PreferredField.user_id == user_id)
            .order_by(PreferredField.created_at)
        )
        return list(session.scalars(statement))

    def replace_preferences(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        field_ids: list[uuid.UUID],
        custom_texts: list[str],
    ) -> list[PreferredField]:
        """Replace all preferences in one transaction."""
        session.execute(
            delete(PreferredField).where(PreferredField.user_id == user_id)
        )
        preferences = [
            PreferredField(user_id=user_id, field_id=field_id)
            for field_id in field_ids
        ]
        preferences.extend(
            PreferredField(user_id=user_id, custom_text=text)
            for text in custom_texts
        )
        session.add_all(preferences)
        session.flush()
        return preferences
