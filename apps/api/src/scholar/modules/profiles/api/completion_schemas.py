"""Profile completion response schemas."""

from __future__ import annotations

from pydantic import BaseModel


class SectionCompletionResponse(BaseModel):
    """Completion status for one profile section."""

    name: str
    required: bool
    complete: bool
    percentage: int
    missing_fields: tuple[str, ...]


class ProfileCompletionResponse(BaseModel):
    """Overall profile completion and readiness."""

    overall_percentage: int
    ready_for_discovery: bool
    sections: tuple[SectionCompletionResponse, ...]
