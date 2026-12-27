"""Enrich eligibility assessments with missing information (Model 13).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-27

Model 13 (Eligibility Assessment) records, per criterion, an explicit status
(eligible / ineligible / insufficient_information / needs_verification) and
the missing information that keeps a student from being marked eligible. The
coarse result column stays within its existing constraint; detailed statuses
live in the criteria and missing_information JSON payloads.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add missing-information and criterion-count columns to assessments."""
    op.add_column(
        "eligibility_assessments",
        sa.Column(
            "missing_information",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )
    op.add_column(
        "eligibility_assessments",
        sa.Column("criteria_version", sa.Integer(), nullable=False, server_default=sa.text("1")),
    )
    op.add_column(
        "eligibility_assessments",
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_eligibility_assessments_assessed_at", "eligibility_assessments", ["assessed_at"])


def downgrade() -> None:
    """Remove the enrichment columns."""
    op.drop_column("eligibility_assessments", "criteria_version")
    op.drop_column("eligibility_assessments", "missing_information")
    op.drop_column("eligibility_assessments", "assessed_at")
    op.drop_index("ix_eligibility_assessments_assessed_at", table_name="eligibility_assessments")