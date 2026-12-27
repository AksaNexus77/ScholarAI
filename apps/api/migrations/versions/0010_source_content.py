"""Store fetched source content for verification evidence (Model 12).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-27

Verification needs the verbatim text behind each source snapshot to validate
claim quotes against official content. The column is nullable so existing rows
remain valid; verification treats missing content as insufficient evidence.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add the source content column."""
    op.add_column("scholarship_sources", sa.Column("content", sa.Text(), nullable=True))


def downgrade() -> None:
    """Remove the source content column."""
    op.drop_column("scholarship_sources", "content")