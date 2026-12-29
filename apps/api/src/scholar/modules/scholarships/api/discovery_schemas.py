"""Pydantic contracts for scholarship discovery (Model 11).

Candidates are always returned as unverified until Model 12 verification marks
them. Unknown information is never presented as verified.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DiscoveryStatus = Literal["queued", "running", "completed", "failed", "budget_exceeded"]
CandidateFundingStatus = Literal["unverified", "fully_funded", "not_fully_funded", "unknown"]


class DiscoveryScope(BaseModel):
    """Optional narrowing of a discovery run."""

    model_config = ConfigDict(extra="forbid")

    field_ids: list[uuid.UUID] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    query: str | None = Field(default=None, max_length=200)
    budget: int = Field(default=25, ge=1, le=200)


class DiscoveryRequest(BaseModel):
    """Start a discovery run for the authenticated student's preferences."""

    model_config = ConfigDict(extra="forbid")

    scope: DiscoveryScope | None = None


class DiscoveryCandidateIngest(BaseModel):
    """A candidate extracted from a source by a worker/adapter."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    url: str = Field(min_length=4, max_length=2000)
    source_type: str = Field(default="other", max_length=40)
    country: str | None = Field(default=None, max_length=100)
    degree_level: str = Field(default="unknown", max_length=40)
    funding_status: str = Field(default="unknown", max_length=40)


class IngestCandidatesRequest(BaseModel):
    """Batch of candidates to ingest into a run."""

    model_config = ConfigDict(extra="forbid")

    candidates: list[DiscoveryCandidateIngest] = Field(min_length=1, max_length=500)


class OfficialSourceResponse(BaseModel):
    """A trusted official source domain."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    domain: str
    source_type: str
    country: str | None
    is_official: bool
    notes: str | None = None
    last_verified_at: datetime | None = None


class DiscoveryCandidateResponse(BaseModel):
    """A deduplicated discovery candidate (never verified by itself)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    url: str
    domain: str
    source_type: str
    country: str | None
    degree_level: str
    funding_status: CandidateFundingStatus
    scholarship_id: uuid.UUID | None
    is_duplicate: bool
    provenance: dict[str, object] = Field(default_factory=dict)
    last_verified_at: datetime | None = None


class DiscoveryFailureResponse(BaseModel):
    """A persisted ingestion failure for one candidate."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str | None
    url: str | None
    reason_code: str
    message: str
    created_at: datetime


class DiscoveryRunResponse(BaseModel):
    """A discovery run with its candidates."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: DiscoveryStatus
    query: str | None
    budget: int
    candidate_count: int
    skipped_count: int = 0
    failure_count: int = 0
    error: str | None = None
    created_at: datetime
    completed_at: datetime | None
    candidates: list[DiscoveryCandidateResponse] = Field(default_factory=list)
    failures: list[DiscoveryFailureResponse] = Field(default_factory=list)


class DiscoveryListResponse(BaseModel):
    """Paginated discovery runs."""

    runs: list[DiscoveryRunResponse]
    next_cursor: int | None = None


class OfficialSourceListResponse(BaseModel):
    """Official source registry entries."""

    sources: list[OfficialSourceResponse]