"""Add profile privacy settings.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-26
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add typed profile privacy settings."""
    op.add_column(
        "student_profiles",
        sa.Column(
            "privacy_settings",
            sa.JSON().with_variant(
                postgresql.JSONB(astext_type=sa.Text()),
                "postgresql",
            ),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Remove profile privacy settings."""
    op.drop_column("student_profiles", "privacy_settings")
