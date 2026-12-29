"""Official source registry and discovery run-history models (Model 11).

Discovery persists where candidates came from (official source registry), the
run that produced them, and deduplicated candidates. It never stores verified
scholarship facts; those live in the ``scholarships`` module and are only written
by the verification flow (Model 12).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column

from scholar.core.db import Base, UUIDPrimaryKeyMixin, json_type

DISCOVERY_STATUSES = ("queued", "running", "completed", "failed", "budget_exceeded")
CANDIDATE_DEGREE_LEVELS = ("masters", "other", "unknown")
CANDIDATE_FUNDING_STATUSES = (
    "unverified",
    "fully_funded",
    "not_fully_funded",
    "unknown",
)
SOURCE_TYPES = ("university", "government", "official_program", "other")


class OfficialSource(UUIDPrimaryKeyMixin, Base):
    """A trusted domain/origin known to host official scholarship information."""

    __tablename__ = "official_sources"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('university', 'government', 'official_program', 'other')",
            name="official_sources_type_valid",
        ),
        CheckConstraint("length(trim(domain)) > 0", name="official_sources_domain_not_blank"),
        UniqueConstraint("domain", name="uq_official_sources_domain"),
        Index("ix_official_sources_official", "is_official"),
    )

    domain: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(Text, nullable=False)
    country: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_official: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DiscoveryRun(UUIDPrimaryKeyMixin, Base):
    """One discovery execution for a student, with budget and scope."""

    __tablename__ = "discovery_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'budget_exceeded')",
            name="discovery_runs_status_valid",
        ),
        CheckConstraint("budget > 0", name="discovery_runs_budget_positive"),
        Index("ix_discovery_runs_user_created", "user_id", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'queued'")
    )
    query: Mapped[str | None] = mapped_column(Text, nullable=True)
    field_ids: Mapped[list[str]] = mapped_column(
        json_type(), nullable=False, server_default=text("'[]'")
    )
    countries: Mapped[list[str]] = mapped_column(
        json_type(), nullable=False, server_default=text("'[]'")
    )
    budget: Mapped[int] = mapped_column(nullable=False, server_default=text("25"))
    candidate_count: Mapped[int] = mapped_column(
        nullable=False, server_default=text("0")
    )
    skipped_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    failure_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DiscoveryCandidate(UUIDPrimaryKeyMixin, Base):
    """A deduplicated candidate discovered during a run (not yet verified)."""

    __tablename__ = "discovery_candidates"
    __table_args__ = (
        CheckConstraint(
            "degree_level IN ('masters', 'other', 'unknown')",
            name="discovery_candidates_degree_valid",
        ),
        CheckConstraint(
            "funding_status IN ('unverified', 'fully_funded', 'not_fully_funded', 'unknown')",
            name="discovery_candidates_funding_valid",
        ),
        UniqueConstraint("run_id", "dedup_key", name="uq_discovery_candidates_run_dedup"),
        Index("ix_discovery_candidates_fingerprint", "fingerprint"),
        Index("ix_discovery_candidates_scholarship", "scholarship_id"),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("discovery_runs.id", ondelete="CASCADE"), nullable=False
    )
    scholarship_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scholarships.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    domain: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'other'"))
    country: Mapped[str | None] = mapped_column(Text, nullable=True)
    degree_level: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'masters'")
    )
    funding_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'unverified'")
    )
    fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    dedup_key: Mapped[str] = mapped_column(Text, nullable=False)
    is_duplicate: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    provenance: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DiscoveryIngestionFailure(UUIDPrimaryKeyMixin, Base):
    """A candidate rejected during ingestion, kept for provenance and review."""

    __tablename__ = "discovery_ingestion_failures"
    __table_args__ = (
        CheckConstraint("length(trim(reason_code)) > 0", name="reason_not_blank"),
        Index("ix_discovery_ingestion_failures_run", "run_id"),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("discovery_runs.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason_code: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )