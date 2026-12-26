"""Language qualification request and response schemas."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

LanguageTest = Literal["ielts", "toefl", "pte", "duolingo", "other"]
VerificationStatus = Literal["pending", "verified", "rejected"]


class LanguageQualificationPayload(BaseModel):
    """Create a language qualification."""

    language: str
    test: LanguageTest
    scores: dict[str, object] = Field(default_factory=dict)
    taken_on: date | None = None
    expires_on: date | None = None
    overall_score: Decimal | None = None
    component_scores: dict[str, object] = Field(default_factory=dict)
    verification_status: VerificationStatus = "pending"
    document_id: uuid.UUID | None = None

    @field_validator("language")
    @classmethod
    def _validate_language(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Language must not be blank.")
        return normalized


class LanguageQualificationUpdatePayload(BaseModel):
    """Partial language qualification update."""

    language: str | None = None
    test: LanguageTest | None = None
    scores: dict[str, object] | None = None
    taken_on: date | None = None
    expires_on: date | None = None
    overall_score: Decimal | None = None
    component_scores: dict[str, object] | None = None
    verification_status: VerificationStatus | None = None
    document_id: uuid.UUID | None = None


class LanguageQualificationResponse(BaseModel):
    """Persisted language qualification."""

    id: uuid.UUID
    user_id: uuid.UUID
    language: str
    test: LanguageTest
    scores: dict[str, object]
    taken_on: date | None
    expires_on: date | None
    overall_score: Decimal | None
    component_scores: dict[str, object]
    verification_status: VerificationStatus
    document_id: uuid.UUID | None


class LanguageQualificationListResponse(BaseModel):
    """Current student's language qualifications."""

    items: list[LanguageQualificationResponse]
