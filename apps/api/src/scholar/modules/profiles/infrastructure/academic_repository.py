"""Persistence repository for owner-scoped academic records."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import cast

from sqlalchemy import delete, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from scholar.modules.profiles.infrastructure.models import AcademicRecord


class AcademicRecordRepository:
    """CRUD persistence for student academic records."""

    def list(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[AcademicRecord]:
        """List one student's records."""
        statement = (
            select(AcademicRecord)
            .where(AcademicRecord.user_id == user_id)
            .order_by(AcademicRecord.start_date, AcademicRecord.created_at)
        )
        return list(session.scalars(statement))

    def get(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        record_id: uuid.UUID,
    ) -> AcademicRecord | None:
        """Get one owner-scoped record."""
        statement = select(AcademicRecord).where(
            AcademicRecord.id == record_id,
            AcademicRecord.user_id == user_id,
        )
        return session.scalars(statement).first()

    def create(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        values: dict[str, object],
    ) -> AcademicRecord:
        """Create one academic record."""
        record = AcademicRecord(
            user_id=user_id,
            level=self._str(values, "level"),
            qualification=self._str(values, "qualification"),
            institution=self._str(values, "institution"),
            department=self._str(values, "department"),
            major=self._str(values, "major"),
            grade=self._decimal(values, "grade"),
            scale=self._decimal(values, "scale"),
            grading_system=self._str(values, "grading_system") or "custom",
            grade_label=self._str(values, "grade_label"),
            year=self._int(values, "year"),
            start_date=self._date(values, "start_date"),
            end_date=self._date(values, "end_date"),
            graduation_status=(self._str(values, "graduation_status") or "in_progress"),
            achievements=self._object(values, "achievements"),
            is_current=bool(values.get("is_current", False)),
        )
        session.add(record)
        session.flush()
        return record

    def update(
        self,
        session: Session,
        *,
        record: AcademicRecord,
        changes: dict[str, object],
    ) -> AcademicRecord:
        """Apply explicit changes to one record."""
        fields = {
            "level",
            "qualification",
            "institution",
            "department",
            "major",
            "grade",
            "scale",
            "grading_system",
            "grade_label",
            "year",
            "start_date",
            "end_date",
            "graduation_status",
            "achievements",
            "is_current",
        }
        for field in fields:
            if field not in changes:
                continue
            value = changes[field]
            if field in {"grade", "scale"}:
                value = Decimal(str(value)) if value is not None else None
            elif field == "year":
                value = int(str(value)) if value is not None else None
            elif field in {"start_date", "end_date"}:
                value = date.fromisoformat(str(value)) if value is not None else None
            elif field == "achievements":
                value = value if isinstance(value, dict) else {}
            setattr(record, field, value)
        session.flush()
        return record

    def delete(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        record_id: uuid.UUID,
    ) -> bool:
        """Delete one owner-scoped record."""
        result = session.execute(
            delete(AcademicRecord).where(
                AcademicRecord.id == record_id,
                AcademicRecord.user_id == user_id,
            )
        )
        return bool(cast(CursorResult[object], result).rowcount)

    def _str(self, values: dict[str, object], key: str) -> str | None:
        value = values.get(key)
        return value if isinstance(value, str) else None

    def _int(self, values: dict[str, object], key: str) -> int | None:
        value = values.get(key)
        return int(str(value)) if value is not None else None

    def _decimal(self, values: dict[str, object], key: str) -> Decimal | None:
        value = values.get(key)
        return Decimal(str(value)) if value is not None else None

    def _date(self, values: dict[str, object], key: str) -> date | None:
        value = values.get(key)
        return date.fromisoformat(str(value)) if value is not None else None

    def _object(self, values: dict[str, object], key: str) -> dict[str, object]:
        value = values.get(key)
        return value if isinstance(value, dict) else {}
