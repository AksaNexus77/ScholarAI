"""Align notification kind constraint with supported categories.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-30

The API contract and ``NotificationService`` support ``verification_changes``
and ``expired_opportunity`` alongside the original seven kinds, but the
database check constraint rejected them. Expand the constraint to all nine.
"""

from __future__ import annotations

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

ALL_KINDS = (
    "'new_match', 'missing_document', 'missing_information', "
    "'deadline_upcoming', 'application_update', 'ready_for_approval', "
    "'browser_connection_problem', 'verification_changes', 'expired_opportunity'"
)
LEGACY_KINDS = (
    "'new_match', 'missing_document', 'missing_information', "
    "'deadline_upcoming', 'application_update', 'ready_for_approval', "
    "'browser_connection_problem'"
)


def upgrade() -> None:
    """Allow every supported notification kind."""
    op.drop_constraint("ck_notifications_kind_valid", "notifications", type_="check")
    op.create_check_constraint(
        "ck_notifications_kind_valid", "notifications", f"kind IN ({ALL_KINDS})"
    )


def downgrade() -> None:
    """Restore the original seven-kind constraint."""
    op.drop_constraint("ck_notifications_kind_valid", "notifications", type_="check")
    op.create_check_constraint(
        "ck_notifications_kind_valid", "notifications", f"kind IN ({LEGACY_KINDS})"
    )
