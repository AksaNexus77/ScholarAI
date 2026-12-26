"""Expand language qualifications with score and verification metadata.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-26
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add language, score, and verification fields."""
    op.add_column(
        "language_qualifications",
        sa.Column(
            "language",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'English'"),
        ),
    )
    op.add_column(
        "language_qualifications",
        sa.Column(
            "overall_score",
            sa.Numeric(precision=12, scale=4),
            nullable=True,
        ),
    )
    op.add_column(
        "language_qualifications",
        sa.Column(
            "component_scores",
            sa.JSON().with_variant(
                postgresql.JSONB(astext_type=sa.Text()),
                "postgresql",
            ),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column(
        "language_qualifications",
        sa.Column(
            "verification_status",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
    )
    op.create_check_constraint(
        "ck_language_qualifications_verification_status_valid",
        "language_qualifications",
        "verification_status IN ('pending', 'verified', 'rejected')",
    )
    op.create_check_constraint(
        "ck_language_qualifications_test_date_range_valid",
        "language_qualifications",
        "expires_on IS NULL OR taken_on IS NULL OR expires_on >= taken_on",
    )


def downgrade() -> None:
    """Remove language score and verification fields."""
    op.drop_constraint(
        "ck_language_qualifications_test_date_range_valid",
        "language_qualifications",
        type_="check",
    )
    op.drop_constraint(
        "ck_language_qualifications_verification_status_valid",
        "language_qualifications",
        type_="check",
    )
    op.drop_column("language_qualifications", "verification_status")
    op.drop_column("language_qualifications", "component_scores")
    op.drop_column("language_qualifications", "overall_score")
    op.drop_column("language_qualifications", "language")
