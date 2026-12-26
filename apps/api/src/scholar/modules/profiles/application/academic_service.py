"""Academic-record use cases."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.profiles.infrastructure.academic_repository import (
    AcademicRecordRepository,
)
from scholar.modules.profiles.infrastructure.models import AcademicRecord

LEVELS = ("bachelors", "masters", "other")
GRADING_SYSTEMS = ("gpa", "percentage", "letter", "custom")
GRADUATION_STATUSES = ("in_progress", "graduated", "withdrawn", "other")


@dataclass(frozen=True)
class AcademicRecordDTO:
    """Academic record response data."""

    id: uuid.UUID
    user_id: uuid.UUID
    level: str
    qualification: str | None
    institution: str | None
    department: str | None
    major: str | None
    grade: Decimal | None
    scale: Decimal | None
    grading_system: str
    grade_label: str | None
    year: int | None
    start_date: date | None
    end_date: date | None
    graduation_status: str
    achievements: dict[str, object]
    is_current: bool


class AcademicRecordService:
    """Validate and coordinate owner-scoped academic records."""

    def __init__(self, repository: AcademicRecordRepository) -> None:
        self._repository = repository

    def list(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[AcademicRecordDTO]:
        """List one student's records."""
        return [self._dto(record) for record in self._repository.list(session, user_id=user_id)]

    def create(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        values: dict[str, object],
    ) -> AcademicRecordDTO:
        """Create and validate an academic record."""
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
        record_id: uuid.UUID,
        changes: dict[str, object],
    ) -> AcademicRecordDTO:
        """Update one owner-scoped record."""
        record = self._repository.get(
            session,
            user_id=user_id,
            record_id=record_id,
        )
        if record is None:
            raise ProblemException(
                404,
                "academic_record_not_found",
                "The requested academic record was not found.",
            )
        merged: dict[str, object] = {
            "level": record.level,
            "qualification": record.qualification,
            "institution": record.institution,
            "department": record.department,
            "major": record.major,
            "grade": record.grade,
            "scale": record.scale,
            "grading_system": record.grading_system,
            "grade_label": record.grade_label,
            "year": record.year,
            "start_date": record.start_date,
            "end_date": record.end_date,
            "graduation_status": record.graduation_status,
            "achievements": record.achievements,
            "is_current": record.is_current,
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
        record_id: uuid.UUID,
    ) -> None:
        """Delete one owner-scoped record."""
        if not self._repository.delete(
            session,
            user_id=user_id,
            record_id=record_id,
        ):
            raise ProblemException(
                404,
                "academic_record_not_found",
                "The requested academic record was not found.",
            )

    def _validate(self, values: dict[str, object]) -> None:
        level = values.get("level")
        if level not in LEVELS:
            raise ProblemException(
                422,
                "invalid_academic_level",
                "The academic level is invalid.",
            )
        grading_system = values.get("grading_system", "custom")
        if grading_system not in GRADING_SYSTEMS:
            raise ProblemException(
                422,
                "invalid_grading_system",
                "The grading system is invalid.",
            )
        status = values.get("graduation_status", "in_progress")
        if status not in GRADUATION_STATUSES:
            raise ProblemException(
                422,
                "invalid_graduation_status",
                "The graduation status is invalid.",
            )
        grade = values.get("grade")
        scale = values.get("scale")
        if (grade is None) != (scale is None):
            raise ProblemException(
                422,
                "invalid_grade_scale",
                "Grade and scale must be provided together.",
            )
        if grade is not None and scale is not None:
            if Decimal(str(grade)) < 0 or Decimal(str(scale)) <= 0:
                raise ProblemException(
                    422,
                    "invalid_grade_scale",
                    "Grade and scale values are invalid.",
                )
            if Decimal(str(grade)) > Decimal(str(scale)):
                raise ProblemException(
                    422,
                    "invalid_grade_scale",
                    "Grade cannot exceed its scale.",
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
                "invalid_study_dates",
                "End date cannot precede start date.",
            )

    def _dto(self, record: AcademicRecord) -> AcademicRecordDTO:
        return AcademicRecordDTO(
            id=record.id,
            user_id=record.user_id,
            level=record.level,
            qualification=record.qualification,
            institution=record.institution,
            department=record.department,
            major=record.major,
            grade=record.grade,
            scale=record.scale,
            grading_system=record.grading_system,
            grade_label=record.grade_label,
            year=record.year,
            start_date=record.start_date,
            end_date=record.end_date,
            graduation_status=record.graduation_status,
            achievements=record.achievements,
            is_current=record.is_current,
        )
