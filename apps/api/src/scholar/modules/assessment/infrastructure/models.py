"""Eligibility assessment and scholarship matching persistence."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from scholar.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin, json_type


class EligibilityAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A deterministic eligibility result for a user and cycle."""

    __tablename__ = "eligibility_assessments"
    __table_args__ = (
        CheckConstraint(
            "result IN ('eligible', 'ineligible', 'unknown')",
            name="result_valid",
        ),
        CheckConstraint("length(input_hash) = 64", name="input_hash_length"),
        UniqueConstraint("id", "user_id"),
        Index("ix_eligibility_assessments_user_cycle", "user_id", "cycle_id"),
        Index("ix_eligibility_assessments_assessed_at", "assessed_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    cycle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scholarship_cycles.id", ondelete="RESTRICT"), nullable=False
    )
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    result: Mapped[str] = mapped_column(Text, nullable=False)
    criteria: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    missing_information: Mapped[list[dict[str, object]]] = mapped_column(
        json_type(), nullable=False, server_default=text("'[]'")
    )
    criteria_version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1")
    )
    input_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)


class ScholarshipMatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A ranked match tied to one eligibility assessment."""

    __tablename__ = "scholarship_matches"
    __table_args__ = (
        CheckConstraint("score >= 0 AND score <= 100", name="score_range"),
        UniqueConstraint("user_id", "assessment_id"),
        ForeignKeyConstraint(
            ["assessment_id", "user_id"],
            ["eligibility_assessments.id", "eligibility_assessments.user_id"],
            ondelete="CASCADE",
        ),
        Index(
            "ix_scholarship_matches_user_score",
            "user_id",
            text("score DESC"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    assessment_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    reasons: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
