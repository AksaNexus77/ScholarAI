"""Persist AI step inputs and sanitized untrusted workflow context.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add persisted step input and workflow context columns."""
    op.add_column(
        "agent_workflows",
        sa.Column("untrusted_context", sa.Text(), nullable=True),
    )
    op.add_column(
        "agent_tasks",
        sa.Column(
            "input",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
    op.add_column(
        "agent_tasks",
        sa.Column("step_index", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )


def downgrade() -> None:
    """Remove persisted step input, ordering, and workflow context columns."""
    op.drop_column("agent_tasks", "step_index")
    op.drop_column("agent_tasks", "input")
    op.drop_column("agent_workflows", "untrusted_context")
