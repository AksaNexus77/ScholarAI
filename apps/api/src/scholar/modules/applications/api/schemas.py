"""Pydantic contracts for application preparation (Model 16)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict

Origin = Literal["profile", "ai_draft", "student_edited", "system"]
ApplicationStatus = Literal[
    "discovered",
    "verified",
    "matched",
    "preparing",
    "missing_information",
    "ready_for_review",
    "awaiting_approval",
    "submitted",
    "submission_unconfirmed",
    "under_review",
    "accepted",
    "rejected",
]


class ChecklistItemResponse(BaseModel):
    key: str
    label: str
    satisfied: bool
    missing: str | None = None


class DraftResponse(BaseModel):
    key: str
    label: str
    text: str
    origin: Origin


class PrepareResponse(BaseModel):
    application_id: uuid.UUID
    cycle_id: uuid.UUID
    status: ApplicationStatus
    version_number: int
    version_hash: str
    checklist: list[ChecklistItemResponse]
    progress: dict[str, int]
    drafts: list[DraftResponse]


class VersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    number: int
    hash: str
    created_at: str
