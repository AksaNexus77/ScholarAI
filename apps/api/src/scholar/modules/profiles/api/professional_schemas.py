"""Professional record request and response schemas."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ExperienceKind = Literal[
    "work",
    "internship",
    "project",
    "leadership",
    "volunteer",
    "publication",
    "award",
    "other",
]


class ExperiencePayload(BaseModel):
    """Create an experience."""

    kind: ExperienceKind
    title: str
    organisation: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    detail: str | None = None
    responsibilities: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    document_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Title must not be blank.")
        return normalized


class ExperienceUpdatePayload(BaseModel):
    """Partial experience update."""

    kind: ExperienceKind | None = None
    title: str | None = None
    organisation: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    detail: str | None = None
    responsibilities: list[str] | None = None
    achievements: list[str] | None = None
    document_id: uuid.UUID | None = None


class ExperienceResponse(BaseModel):
    """Persisted experience."""

    id: uuid.UUID
    user_id: uuid.UUID
    kind: ExperienceKind
    title: str
    organisation: str | None
    start_date: date | None
    end_date: date | None
    detail: str | None
    responsibilities: list[str]
    achievements: list[str]
    document_id: uuid.UUID | None


class ExperienceListResponse(BaseModel):
    """Current student's experiences."""

    items: list[ExperienceResponse]


class SkillPayload(BaseModel):
    """Create a skill."""

    name: str

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Skill name must not be blank.")
        return normalized


class SkillResponse(BaseModel):
    """Persisted skill."""

    id: uuid.UUID
    user_id: uuid.UUID
    name: str


class SkillListResponse(BaseModel):
    """Current student's skills."""

    items: list[SkillResponse]
