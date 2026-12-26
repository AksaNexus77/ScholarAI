"""Persistence repository for language qualifications."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from scholar.modules.profiles.infrastructure.models import LanguageQualification


class LanguageQualificationRepository:
    """Owner-scoped language qualification persistence."""

    def list(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[LanguageQualification]:
        """List one student's qualifications."""
        statement = (
            select(LanguageQualification)
            .where(LanguageQualification.user_id == user_id)
            .order_by(LanguageQualification.taken_on, LanguageQualification.created_at)
        )
        return list(session.scalars(statement))

    def get(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        qualification_id: uuid.UUID,
    ) -> LanguageQualification | None:
        """Get one owner-scoped qualification."""
        statement = select(LanguageQualification).where(
            LanguageQualification.id == qualification_id,
            LanguageQualification.user_id == user_id,
        )
        return session.scalars(statement).first()

    def create(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        values: dict[str, object],
    ) -> LanguageQualification:
        """Create one qualification."""
        record = LanguageQualification(
            user_id=user_id,
            language=self._str(values, "language") or "English",
            test=self._str(values, "test") or "other",
            scores=self._object(values, "scores"),
            taken_on=self._date(values, "taken_on"),
            expires_on=self._date(values, "expires_on"),
            overall_score=self._decimal(values, "overall_score"),
            component_scores=self._object(values, "component_scores"),
            verification_status=(
                self._str(values, "verification_status") or "pending"
            ),
            document_id=self._uuid(values, "document_id"),
        )
        session.add(record)
        session.flush()
        return record

    def update(
        self,
        session: Session,
        *,
        record: LanguageQualification,
        changes: dict[str, object],
    ) -> LanguageQualification:
        """Apply explicit changes."""
        fields = {
            "language",
            "test",
            "scores",
            "taken_on",
            "expires_on",
            "overall_score",
            "component_scores",
            "verification_status",
            "document_id",
        }
        for field in fields:
            if field not in changes:
                continue
            value = changes[field]
            if field in {"taken_on", "expires_on"}:
                value = date.fromisoformat(str(value)) if value is not None else None
            elif field == "overall_score":
                value = Decimal(str(value)) if value is not None else None
            elif field in {"scores", "component_scores"}:
                value = value if isinstance(value, dict) else {}
            elif field == "document_id":
                value = uuid.UUID(str(value)) if value is not None else None
            setattr(record, field, value)
        session.flush()
        return record

    def delete(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        qualification_id: uuid.UUID,
    ) -> bool:
        """Delete one owner-scoped qualification."""
        result = session.execute(
            delete(LanguageQualification).where(
                LanguageQualification.id == qualification_id,
                LanguageQualification.user_id == user_id,
            )
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]

    def _str(self, values: dict[str, object], key: str) -> str | None:
        value = values.get(key)
        return value if isinstance(value, str) else None

    def _date(self, values: dict[str, object], key: str) -> date | None:
        value = values.get(key)
        return date.fromisoformat(str(value)) if value is not None else None

    def _decimal(self, values: dict[str, object], key: str) -> Decimal | None:
        value = values.get(key)
        return Decimal(str(value)) if value is not None else None

    def _object(self, values: dict[str, object], key: str) -> dict[str, object]:
        value = values.get(key)
        return value if isinstance(value, dict) else {}

    def _uuid(self, values: dict[str, object], key: str) -> uuid.UUID | None:
        value = values.get(key)
        return uuid.UUID(str(value)) if value is not None else None
