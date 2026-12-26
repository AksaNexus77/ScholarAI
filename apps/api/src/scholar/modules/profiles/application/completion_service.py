"""Profile completion use cases."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from scholar.modules.documents.public import list_document_summaries
from scholar.modules.profiles.domain.completion import (
    ProfileCompletionResult,
    calculate_completion,
)
from scholar.modules.profiles.infrastructure.completion_repository import (
    CompletionRepository,
)


@dataclass(frozen=True)
class CompletionDTO:
    """Profile completion response."""

    overall_percentage: int
    ready_for_discovery: bool
    sections: tuple[dict[str, object], ...]


class CompletionService:
    """Calculate completion from persisted profile data."""

    def __init__(self, repository: CompletionRepository) -> None:
        self._repository = repository

    def calculate(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> CompletionDTO:
        """Calculate the current student's completion."""
        profile = self._repository.profile(session, user_id=user_id)
        personal_missing = self._personal_missing(profile)
        document_count = len(list_document_summaries(session, user_id=user_id))
        result = calculate_completion(
            personal_missing=personal_missing,
            academic_count=self._repository.academic_count(
                session,
                user_id=user_id,
            ),
            professional_count=self._repository.professional_count(
                session,
                user_id=user_id,
            ),
            language_count=self._repository.language_count(
                session,
                user_id=user_id,
            ),
            document_count=document_count,
        )
        return self._dto(result)

    def _personal_missing(self, profile: object) -> tuple[str, ...]:
        if profile is None:
            return (
                "name",
                "nationality",
                "country",
                "contact",
                "dob",
                "address",
            )
        missing: list[str] = []
        for field in (
            "name",
            "nationality",
            "residence",
            "contact",
            "dob",
            "address",
        ):
            if not getattr(profile, field):
                missing.append("country" if field == "residence" else field)
        return tuple(missing)

    def _dto(self, result: ProfileCompletionResult) -> CompletionDTO:
        sections = tuple(
            {
                "name": section.name,
                "required": section.required,
                "complete": section.complete,
                "percentage": section.percentage,
                "missing_fields": section.missing_fields,
            }
            for section in result.sections
        )
        return CompletionDTO(
            overall_percentage=result.overall_percentage,
            ready_for_discovery=result.ready_for_discovery,
            sections=sections,
        )
