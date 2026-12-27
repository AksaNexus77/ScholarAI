"""Add verification metadata, review queue, and evidence state (Model 12).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-27

Model 12 (Scholarship Verification) tracks when a cycle was last checked,
conflicts that require human review, and the persisted verification decision.
No cycle can become ``verified_fully_funded`` without A1 evidence from an
official source (enforced in the service and in the database check).
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Extend cycles with verification metadata and add the review queue."""
    op.add_column(
        "scholarship_cycles",
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "scholarship_cycles",
        sa.Column("verified_status", sa.Text(), nullable=False, server_default=sa.text("'needs_verification'")),
    )
    op.add_column(
        "scholarship_cycles",
        sa.Column("verification_note", sa.Text(), nullable=True),
    )
    op.create_check_constraint(
        "ck_scholarship_cycles_verified_status_valid",
        "scholarship_cycles",
        "verified_status IN ('verified', 'needs_verification', 'rejected', 'expired', 'source_unavailable')",
    )
    op.create_check_constraint(
        "ck_scholarship_cycles_verified_requires_timestamp",
        "scholarship_cycles",
        "verified_status <> 'verified' OR verified_at IS NOT NULL",
    )
    op.create_index(
        "ix_scholarship_cycles_last_checked",
        "scholarship_cycles",
        ["last_checked_at"],
    )

    op.create_table(
        "verification_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("cycle_id", sa.Uuid(), sa.ForeignKey("scholarship_cycles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_id", sa.Uuid(), sa.ForeignKey("scholarship_claims.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'open'")),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("resolved_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('open', 'accepted', 'rejected')",
            name="verification_reviews_status_valid",
        ),
        sa.CheckConstraint("length(trim(reason)) > 0", name="verification_reviews_reason_not_blank"),
        sa.Index("ix_verification_reviews_cycle_status", "cycle_id", "status"),
        sa.Index("ix_verification_reviews_claim", "claim_id"),
    )


def downgrade() -> None:
    """Drop verification metadata and the review queue."""
    op.drop_index("ix_verification_reviews_claim", table_name="verification_reviews")
    op.drop_index("ix_verification_reviews_cycle_status", table_name="verification_reviews")
    op.drop_table("verification_reviews")
    op.drop_index("ix_scholarship_cycles_last_checked", table_name="scholarship_cycles")
    op.drop_constraint(
        "ck_scholarship_cycles_verified_requires_timestamp",
        "scholarship_cycles",
        type_="check",
    )
    op.drop_constraint(
        "ck_scholarship_cycles_verified_status_valid",
        "scholarship_cycles",
        type_="check",
    )
    op.drop_column("scholarship_cycles", "verification_note")
    op.drop_column("scholarship_cycles", "verified_status")
    op.drop_column("scholarship_cycles", "last_checked_at")