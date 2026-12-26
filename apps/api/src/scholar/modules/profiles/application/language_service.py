"""Language qualification use cases."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.profiles.infrastructure.language_repository import (
    LanguageQualificationRepository,
)
from scholar.modules.profiles.infrastructure.models import LanguageQualification

TESTS = ("ielts", "toefl", "pte", "duolingo", "other")
VERIFICATION_STATUSES = ("pending", "verified", "rejected")


@dataclass(frozen=True)
class LanguageQualificationDTO:
    """Language qualification response."""

    id: uuid.UUID
    user_id: uuid.UUID
    language: str
    test: str
    scores: dict[str, object]
    taken_on: date | None
    expires_on: date | None
    overall_score: Decimal | None
    component_scores: dict[str, object]
    verification_status: str
    document_id: uuid.UUID | None


class LanguageQualificationService:
    """Validate and coordinate language qualifications."""

    def __init__(self, repository: LanguageQualificationRepository) -> None:
        self._repository = repository

    def list(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[LanguageQualificationDTO]:
        """List one student's qualifications."""
        return [self._dto(record) for record in self._repository.list(session, user_id=user_id)]

    def create(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        values: dict[str, object],
    ) -> LanguageQualificationDTO:
        """Create and validate a qualification."""
        self._validate(values)
        record = self._repository.create(
            session,
            user_id=user_id,
            values=values,
        )
        return self._dto(record)

    def update(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        qualification_id: uuid.UUID,
        changes: dict[str, object],
    ) -> LanguageQualificationDTO:
        """Update one owner-scoped qualification."""
        record = self._repository.get(
            session,
            user_id=user_id,
            qualification_id=qualification_id,
        )
        if record is None:
            raise ProblemException(
                404,
                "language_qualification_not_found",
                "The requested language qualification was not found.",
            )
        merged: dict[str, object] = {
            "language": record.language,
            "test": record.test,
            "scores": record.scores,
            "taken_on": record.taken_on,
            "expires_on": record.expires_on,
            "overall_score": record.overall_score,
            "component_scores": record.component_scores,
            "verification_status": record.verification_status,
            "document_id": record.document_id,
        }
        merged.update(changes)
        self._validate(merged)
        updated = self._repository.update(
            session,
            record=record,
            changes=changes,
        )
        return self._dto(updated)

    def delete(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        qualification_id: uuid.UUID,
    ) -> None:
        """Delete one owner-scoped qualification."""
        if not self._repository.delete(
            session,
            user_id=user_id,
            qualification_id=qualification_id,
        ):
            raise ProblemException(
                404,
                "language_qualification_not_found",
                "The requested language qualification was not found.",
            )

    def _validate(self, values: dict[str, object]) -> None:
        language = values.get("language")
        test = values.get("test")
        status = values.get("verification_status", "pending")
        if not isinstance(language, str) or not language.strip():
            raise ProblemException(
                422,
                "invalid_language",
                "Language must not be blank.",
            )
        if test not in TESTS:
            raise ProblemException(
                422,
                "invalid_language_test",
                "The language test is invalid.",
            )
        if status not in VERIFICATION_STATUSES:
            raise ProblemException(
                422,
                "invalid_verification_status",
                "The verification status is invalid.",
            )
        overall_score = values.get("overall_score")
        if overall_score is not None and Decimal(str(overall_score)) < 0:
            raise ProblemException(
                422,
                "invalid_overall_score",
                "Overall score cannot be negative.",
            )
        taken_on = values.get("taken_on")
        expires_on = values.get("expires_on")
        if (
            taken_on is not None
            and expires_on is not None
            and date.fromisoformat(str(expires_on)) < date.fromisoformat(str(taken_on))
        ):
            raise ProblemException(
                422,
                "invalid_test_dates",
                "Expiry date cannot precede test date.",
            )

    def _dto(
        self,
        record: LanguageQualification,
    ) -> LanguageQualificationDTO:
        return LanguageQualificationDTO(
            id=record.id,
            user_id=record.user_id,
            language=record.language,
            test=record.test,
            scores=record.scores,
            taken_on=record.taken_on,
            expires_on=record.expires_on,
            overall_score=record.overall_score,
            component_scores=record.component_scores,
            verification_status=record.verification_status,
            document_id=record.document_id,
        )
