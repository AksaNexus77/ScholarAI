"""Add discovery provenance, budget counters, and ingestion failures.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Persist discovery provenance, run counters, and failure records."""
    op.add_column(
        "official_sources",
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "discovery_runs",
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "discovery_runs",
        sa.Column("failure_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column("discovery_runs", sa.Column("error", sa.Text(), nullable=True))
    op.add_column(
        "discovery_candidates",
        sa.Column(
            "provenance",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
    op.add_column(
        "discovery_candidates",
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "discovery_ingestion_failures",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "run_id",
            sa.Uuid(),
            sa.ForeignKey("discovery_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("reason_code", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "length(trim(reason_code)) > 0",
            name="ck_discovery_ingestion_failures_reason_not_blank",
        ),
        sa.Index("ix_discovery_ingestion_failures_run", "run_id"),
    )


def downgrade() -> None:
    """Remove discovery provenance, counters, and failure records."""
    op.drop_index("ix_discovery_ingestion_failures_run", table_name="discovery_ingestion_failures")
    op.drop_table("discovery_ingestion_failures")
    op.drop_column("discovery_candidates", "last_verified_at")
    op.drop_column("discovery_candidates", "provenance")
    op.drop_column("discovery_runs", "error")
    op.drop_column("discovery_runs", "failure_count")
    op.drop_column("discovery_runs", "skipped_count")
    op.drop_column("official_sources", "last_verified_at")
