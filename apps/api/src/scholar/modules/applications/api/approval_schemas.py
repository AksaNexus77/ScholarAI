"""Pydantic contracts for application approval and submission (Model 17)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict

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


class ApprovalRequest(BaseModel):
    """Request approval for a specific immutable version."""

    model_config = ConfigDict(extra="forbid")

    version_id: uuid.UUID


class ApprovalResponse(BaseModel):
    approval_id: uuid.UUID
    version_id: uuid.UUID
    hash: str
    expires_at: str


class SubmitRequest(BaseModel):
    """Submit with the explicit approval for the exact version."""

    model_config = ConfigDict(extra="forbid")

    version_id: uuid.UUID
    approval_id: uuid.UUID


class SubmitResponse(BaseModel):
    application_id: uuid.UUID
    status: ApplicationStatus
    submission_state: Literal["confirmed", "unconfirmed"]
    reference: str | None = None


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: Literal["under_review", "accepted", "rejected"]


class ApplicationStatusResponse(BaseModel):
    application_id: uuid.UUID
    status: ApplicationStatus
