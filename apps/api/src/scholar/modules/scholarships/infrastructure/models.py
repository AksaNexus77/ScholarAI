"""Scholarship catalogue, evidence, requirements, and funding models."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from scholar.core.db import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, json_type


class Scholarship(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A master's scholarship programme or award family."""

    __tablename__ = "scholarships"
    __table_args__ = (
        CheckConstraint("degree_level = 'masters'", name="degree_level_masters"),
        UniqueConstraint("organisation", "name"),
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    organisation: Mapped[str] = mapped_column(Text, nullable=False)
    country: Mapped[str] = mapped_column(Text, nullable=False)
    degree_level: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'masters'")
    )
    official_url: Mapped[str] = mapped_column(Text, nullable=False)


class ScholarshipCycle(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A verified yearly scholarship intake."""

    __tablename__ = "scholarship_cycles"
    __table_args__ = (
        CheckConstraint(
            "funding_status IN ('verified_fully_funded', "
            "'funding_needs_verification', 'not_fully_funded', "
            "'source_unavailable', 'deadline_expired')",
            name="funding_status_valid",
        ),
        CheckConstraint(
            "funding_status <> 'verified_fully_funded' OR verified_at IS NOT NULL",
            name="verified_funding_has_timestamp",
        ),
        UniqueConstraint("scholarship_id", "intake"),
        Index("ix_scholarship_cycles_funding_deadline", "funding_status", "deadline_at"),
        Index("ix_scholarship_cycles_deadline", "deadline_at"),
    )

    scholarship_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scholarships.id", ondelete="CASCADE"), nullable=False
    )
    intake: Mapped[str] = mapped_column(Text, nullable=False)
    deadline_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    timezone: Mapped[str] = mapped_column(Text, nullable=False)
    apply_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    funding_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'source_unavailable'")
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    verified_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'needs_verification'")
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    verification_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    revision: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1")
    )


class ScholarshipSource(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A fetched official source page or snapshot."""

    __tablename__ = "scholarship_sources"
    __table_args__ = (Index("ix_scholarship_sources_cycle_id", "cycle_id"),)

    cycle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scholarship_cycles.id", ondelete="CASCADE"), nullable=False
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    official: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    content_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    snapshot_key: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)


class ScholarshipClaim(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An evidence-backed scholarship fact."""

    __tablename__ = "scholarship_claims"
    __table_args__ = (
        CheckConstraint("length(trim(quote)) > 0", name="quote_not_blank"),
        Index("ix_scholarship_claims_cycle_kind", "cycle_id", "kind"),
    )

    cycle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scholarship_cycles.id", ondelete="CASCADE"), nullable=False
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scholarship_sources.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    quote: Mapped[str] = mapped_column(Text, nullable=False)


class ScholarshipField(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """An academic field covered by a scholarship."""

    __tablename__ = "scholarship_fields"
    __table_args__ = (UniqueConstraint("scholarship_id", "field_id"),)

    scholarship_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scholarships.id", ondelete="CASCADE"), nullable=False
    )
    field_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("academic_fields.id", ondelete="RESTRICT"), nullable=False
    )


class ScholarshipRequirement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A structured eligibility, nationality, language, or document rule."""

    __tablename__ = "scholarship_requirements"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('eligibility', 'nationality', 'language', 'documents')",
            name="kind_valid",
        ),
        Index("ix_scholarship_requirements_cycle_id", "cycle_id"),
    )

    cycle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scholarship_cycles.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    rule: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    mandatory: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    claim_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scholarship_claims.id", ondelete="SET NULL"), nullable=True
    )


class ScholarshipFunding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A funding benefit for a scholarship cycle."""

    __tablename__ = "scholarship_funding"
    __table_args__ = (
        UniqueConstraint("cycle_id", "benefit"),
        CheckConstraint(
            "(amount IS NULL AND currency IS NULL) OR "
            "(amount IS NOT NULL AND currency IS NOT NULL)",
            name="amount_currency_pair",
        ),
    )

    cycle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scholarship_cycles.id", ondelete="CASCADE"), nullable=False
    )
    benefit: Mapped[str] = mapped_column(Text, nullable=False)
    coverage: Mapped[str | None] = mapped_column(Text, nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(Text, nullable=True)
    claim_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scholarship_claims.id", ondelete="SET NULL"), nullable=True
    )


class VerificationReview(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A verification conflict or low-confidence item awaiting a human decision."""

    __tablename__ = "verification_reviews"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'accepted', 'rejected')",
            name="verification_reviews_status_valid",
        ),
        CheckConstraint("length(trim(reason)) > 0", name="verification_reviews_reason_not_blank"),
        Index("ix_verification_reviews_cycle_status", "cycle_id", "status"),
        Index("ix_verification_reviews_claim", "claim_id"),
    )

    cycle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scholarship_cycles.id", ondelete="CASCADE"), nullable=False
    )
    claim_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scholarship_claims.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'open'")
    )
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PortalPolicy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An administrative policy for a browser portal origin."""

    __tablename__ = "portal_policies"
    __table_args__ = (
        CheckConstraint(
            "policy IN ('allowed', 'manual_only', 'unknown')",
            name="policy_valid",
        ),
        UniqueConstraint("origin"),
    )

    origin: Mapped[str] = mapped_column(Text, nullable=False)
    policy: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'unknown'")
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
