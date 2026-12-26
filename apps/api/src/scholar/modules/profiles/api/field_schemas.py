"""Academic field and preference schemas."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

FieldLevel = Literal[
    "category",
    "discipline",
    "specialization",
    "sub_specialization",
]


class FieldResponse(BaseModel):
    """One taxonomy field."""

    id: uuid.UUID
    parent_id: uuid.UUID | None
    level: str
    name: str


class FieldListResponse(BaseModel):
    """Paginated taxonomy fields."""

    items: list[FieldResponse]
    total: int
    next_cursor: int


class PreferenceResponse(BaseModel):
    """One selected field or custom preference."""

    id: uuid.UUID
    field_id: uuid.UUID | None
    custom_text: str | None


class PreferencePayload(BaseModel):
    """Atomic preference replacement payload."""

    fields: list[uuid.UUID] = Field(default_factory=list)
    custom_fields: list[str] = Field(default_factory=list)

    @field_validator("custom_fields")
    @classmethod
    def _validate_custom_fields(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        for value in values:
            text = value.strip()
            if not text:
                raise ValueError("Custom field names must not be blank.")
            normalized.append(text)
        return normalized


class PreferenceListResponse(BaseModel):
    """Current preference set."""

    items: list[PreferenceResponse]
