"""Academic-record request and response schemas."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

AcademicLevel = Literal["bachelors", "masters", "other"]
GradingSystem = Literal["gpa", "percentage", "letter", "custom"]
GraduationStatus = Literal["in_progress", "graduated", "withdrawn", "other"]


class AcademicRecordPayload(BaseModel):
    """Editable academic-record fields."""

    level: AcademicLevel
    qualification: str | None = None
    institution: str | None = None
    department: str | None = None
    major: str | None = None
    grade: Decimal | None = None
    scale: Decimal | None = None
    grading_system: GradingSystem = "custom"
    grade_label: str | None = None
    year: int | None = Field(default=None, ge=1900, le=2100)
    start_date: date | None = None
    end_date: date | None = None
    graduation_status: GraduationStatus = "in_progress"
    achievements: dict[str, object] = Field(default_factory=dict)
    is_current: bool = False

    @field_validator(
        "qualification",
        "institution",
        "department",
        "major",
        "grade_label",
    )
    @classmethod
    def _validate_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text fields must not be blank.")
        return normalized


class AcademicRecordUpdatePayload(BaseModel):
    """Partial academic-record update."""

    level: AcademicLevel | None = None
    qualification: str | None = None
    institution: str | None = None
    department: str | None = None
    major: str | None = None
    grade: Decimal | None = None
    scale: Decimal | None = None
    grading_system: GradingSystem | None = None
    grade_label: str | None = None
    year: int | None = Field(default=None, ge=1900, le=2100)
    start_date: date | None = None
    end_date: date | None = None
    graduation_status: GraduationStatus | None = None
    achievements: dict[str, object] | None = None
    is_current: bool | None = None


class AcademicRecordResponse(BaseModel):
    """Persisted academic record."""

    id: uuid.UUID
    user_id: uuid.UUID
    level: AcademicLevel
    qualification: str | None
    institution: str | None
    department: str | None
    major: str | None
    grade: Decimal | None
    scale: Decimal | None
    grading_system: GradingSystem
    grade_label: str | None
    year: int | None
    start_date: date | None
    end_date: date | None
    graduation_status: GraduationStatus
    achievements: dict[str, object]
    is_current: bool


class AcademicRecordListResponse(BaseModel):
    """Current student's academic records."""

    items: list[AcademicRecordResponse]
