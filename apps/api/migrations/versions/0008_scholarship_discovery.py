"""Add scholarship discovery registry, run history, and field metadata.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-27

Model 11 (ScholarAI Discovery) persists official source registry entries,
discovery run/workflow history, deduplication keys, and the academic-field
linkage used to scope candidates. Scholar content itself continues to live in
the ``scholarships`` tables defined in ``0001``.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create discovery registry and run-history tables."""
    op.create_table(
        "official_sources",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("domain", sa.Text(), nullable=False),
        sa.Column("source_type", sa.Text(), nullable=False),
        sa.Column("country", sa.Text(), nullable=True),
        sa.Column("is_official", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "source_type IN ('university', 'government', 'official_program', 'other')",
            name="official_sources_type_valid",
        ),
        sa.CheckConstraint("length(trim(domain)) > 0", name="official_sources_domain_not_blank"),
        sa.UniqueConstraint("domain", name="uq_official_sources_domain"),
        sa.Index("ix_official_sources_official", "is_official"),
    )

    op.create_table(
        "discovery_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'queued'")),
        sa.Column("query", sa.Text(), nullable=True),
        sa.Column("field_ids", sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("countries", sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("budget", sa.Integer(), nullable=False, server_default=sa.text("25")),
        sa.Column("candidate_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'budget_exceeded')",
            name="discovery_runs_status_valid",
        ),
        sa.CheckConstraint("budget > 0", name="discovery_runs_budget_positive"),
        sa.Index("ix_discovery_runs_user_created", "user_id", "created_at"),
    )

    op.create_table(
        "discovery_candidates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("run_id", sa.Uuid(), sa.ForeignKey("discovery_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scholarship_id", sa.Uuid(), sa.ForeignKey("scholarships.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("domain", sa.Text(), nullable=False),
        sa.Column("source_type", sa.Text(), nullable=False, server_default=sa.text("'other'")),
        sa.Column("country", sa.Text(), nullable=True),
        sa.Column("degree_level", sa.Text(), nullable=False, server_default=sa.text("'masters'")),
        sa.Column("funding_status", sa.Text(), nullable=False, server_default=sa.text("'unverified'")),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("is_duplicate", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("dedup_key", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "degree_level IN ('masters', 'other', 'unknown')",
            name="discovery_candidates_degree_valid",
        ),
        sa.CheckConstraint(
            "funding_status IN ('unverified', 'fully_funded', 'not_fully_funded', 'unknown')",
            name="discovery_candidates_funding_valid",
        ),
        sa.UniqueConstraint("run_id", "dedup_key", name="uq_discovery_candidates_run_dedup"),
        sa.Index("ix_discovery_candidates_fingerprint", "fingerprint"),
        sa.Index("ix_discovery_candidates_scholarship", "scholarship_id"),
    )


def downgrade() -> None:
    """Drop discovery registry and run-history tables."""
    op.drop_table("discovery_candidates")
    op.drop_table("discovery_runs")
    op.drop_table("official_sources")