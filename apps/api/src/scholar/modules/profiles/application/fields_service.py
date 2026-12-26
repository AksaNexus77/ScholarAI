"""Academic-field search and preference use cases."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.profiles.domain.academic_fields import FIELD_LEVELS
from scholar.modules.profiles.infrastructure.field_repository import (
    AcademicFieldRepository,
)
from scholar.modules.profiles.infrastructure.models import (
    AcademicField,
    PreferredField,
)


@dataclass(frozen=True)
class FieldDTO:
    """Academic taxonomy field."""

    id: uuid.UUID
    parent_id: uuid.UUID | None
    level: str
    name: str


@dataclass(frozen=True)
class PreferenceDTO:
    """One selected field or custom text preference."""

    id: uuid.UUID
    field_id: uuid.UUID | None
    custom_text: str | None


class AcademicFieldService:
    """Search taxonomy and atomically replace preferences."""

    def __init__(self, repository: AcademicFieldRepository) -> None:
        self._repository = repository

    def search(
        self,
        session: Session,
        *,
        query: str | None,
        level: str | None,
        parent_id: uuid.UUID | None,
        cursor: int,
        limit: int,
    ) -> tuple[list[FieldDTO], int, int]:
        """Search fields with offset cursor pagination."""
        if level is not None and level not in FIELD_LEVELS:
            raise ProblemException(
                422,
                "invalid_field_level",
                "The academic-field level is invalid.",
            )
        if parent_id is not None:
            parent = self._repository.get_field(session, parent_id)
            if parent is None:
                raise ProblemException(
                    404,
                    "field_not_found",
                    "The parent academic field was not found.",
                )
        fields, total = self._repository.search(
            session,
            query=query,
            level=level,
            parent_id=parent_id,
            offset=cursor,
            limit=limit,
        )
        next_cursor = cursor + len(fields)
        return [self._field_dto(field) for field in fields], total, next_cursor

    def list_preferences(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[PreferenceDTO]:
        """List one student's preferences."""
        return [
            self._preference_dto(preference)
            for preference in self._repository.list_preferences(
                session,
                user_id=user_id,
            )
        ]

    def replace_preferences(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        field_ids: list[uuid.UUID],
        custom_texts: list[str],
    ) -> list[PreferenceDTO]:
        """Replace preferences with duplicate validation."""
        unique_field_ids = list(dict.fromkeys(field_ids))
        normalized_custom = list(dict.fromkeys(text.strip().casefold() for text in custom_texts))
        if len(unique_field_ids) != len(field_ids):
            raise ProblemException(
                409,
                "duplicate_preference",
                "Duplicate field preferences are not allowed.",
            )
        if len(normalized_custom) != len(custom_texts):
            raise ProblemException(
                409,
                "duplicate_preference",
                "Duplicate custom preferences are not allowed.",
            )
        for field_id in unique_field_ids:
            if self._repository.get_field(session, field_id) is None:
                raise ProblemException(
                    404,
                    "field_not_found",
                    "A selected academic field was not found.",
                )
        preferences = self._repository.replace_preferences(
            session,
            user_id=user_id,
            field_ids=unique_field_ids,
            custom_texts=[text.strip() for text in custom_texts],
        )
        return [self._preference_dto(preference) for preference in preferences]

    def _field_dto(self, field: AcademicField) -> FieldDTO:
        return FieldDTO(
            id=field.id,
            parent_id=field.parent_id,
            level=field.level,
            name=field.name,
        )

    def _preference_dto(self, preference: PreferredField) -> PreferenceDTO:
        return PreferenceDTO(
            id=preference.id,
            field_id=preference.field_id,
            custom_text=preference.custom_text,
        )
