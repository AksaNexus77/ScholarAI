"""Add per-user notification preferences (Model 20).

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-27

Model 20 (Notifications and Tracking) lets students control which channels and
notification kinds they receive. Preferences are per user; absence of a row
means defaults (in-app on, email off unless configured).
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the notification preferences table."""
    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("in_app_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("deadline_reminders", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("verification_updates", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("expired_notices", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("application_updates", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", name="uq_notification_preferences_user"),
    )


def downgrade() -> None:
    """Drop the notification preferences table."""
    op.drop_table("notification_preferences")