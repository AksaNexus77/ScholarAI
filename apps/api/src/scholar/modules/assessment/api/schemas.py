"""Pydantic contracts for eligibility assessment (Model 13)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CriterionStatus = Literal[
    "eligible",
    "ineligible",
    "insufficient_information",
    "needs_verification",
]
AssessmentResult = Literal["eligible", "ineligible", "unknown"]


class CriterionResponse(BaseModel):
    """One evaluated requirement."""

    kind: str
    status: CriterionStatus
    reason: str
    missing: str | None = None


class MissingItem(BaseModel):
    """A piece of missing information."""

    kind: str
    missing: str | None = None
    reason: str | None = None


class AssessmentResponse(BaseModel):
    """A persisted eligibility assessment."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    cycle_id: uuid.UUID
    result: AssessmentResult
    criteria: dict[str, object]
    missing_information: list[MissingItem]
    input_hash: str


class AssessRequest(BaseModel):
    """Optional student facts override; by default the profile is used."""

    model_config = ConfigDict(extra="forbid")

    nationality: str | None = None
    degree_level: str | None = None
    gpa: float | None = None
    gpa_scale: float | None = None
    fields: list[str] = Field(default_factory=list)
    language_tests: list[dict[str, object]] = Field(default_factory=list)
    has_documents: bool = False