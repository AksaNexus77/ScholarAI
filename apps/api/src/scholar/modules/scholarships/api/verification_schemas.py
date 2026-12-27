"""Pydantic contracts for scholarship verification (Model 12)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

VerifiedStatus = Literal[
    "verified",
    "needs_verification",
    "rejected",
    "expired",
    "source_unavailable",
]
FundingStatus = Literal[
    "verified_fully_funded",
    "funding_needs_verification",
    "not_fully_funded",
    "source_unavailable",
    "deadline_expired",
]


class VerificationSourceIn(BaseModel):
    """An official source snapshot for a cycle."""

    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=4, max_length=2000)
    official: bool = True
    content: str = Field(min_length=1)


class VerificationClaimIn(BaseModel):
    """An evidence-backed claim with a verbatim quote."""

    model_config = ConfigDict(extra="forbid")

    source_url: str = Field(min_length=4, max_length=2000)
    kind: str = Field(min_length=1, max_length=100)
    value: dict[str, object] = Field(default_factory=dict)
    quote: str = Field(min_length=1, max_length=4000)


class VerificationResult(BaseModel):
    """Outcome of verifying a cycle."""

    cycle_id: uuid.UUID
    funding_status: FundingStatus
    verified_status: VerifiedStatus
    verified_at: datetime | None
    reasons: list[str]


class ReviewItem(BaseModel):
    """An open verification review item."""

    id: uuid.UUID
    cycle_id: uuid.UUID
    reason: str
    status: str
    claim_id: uuid.UUID | None


class CycleVerificationResponse(BaseModel):
    """Cycle state with verification metadata and any open reviews."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    funding_status: str
    verified_status: VerifiedStatus
    verified_at: datetime | None
    last_checked_at: datetime | None
    revision: int
    reviews: list[ReviewItem] = Field(default_factory=list)