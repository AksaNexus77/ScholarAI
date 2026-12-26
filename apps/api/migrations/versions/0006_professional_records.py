"""Expand professional records with responsibilities and supporting documents.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-26
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add professional-record details and document ownership."""
    op.add_column(
        "experiences",
        sa.Column(
            "responsibilities",
            sa.JSON().with_variant(
                postgresql.JSONB(astext_type=sa.Text()),
                "postgresql",
            ),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )
    op.add_column(
        "experiences",
        sa.Column(
            "achievements",
            sa.JSON().with_variant(
                postgresql.JSONB(astext_type=sa.Text()),
                "postgresql",
            ),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )
    op.add_column("experiences", sa.Column("document_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_experiences_document_id_user_id_student_documents",
        "experiences",
        "student_documents",
        ["document_id", "user_id"],
        ["id", "user_id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """Remove professional-record details and document ownership."""
    op.drop_constraint(
        "fk_experiences_document_id_user_id_student_documents",
        "experiences",
        type_="foreignkey",
    )
    op.drop_column("experiences", "document_id")
    op.drop_column("experiences", "achievements")
    op.drop_column("experiences", "responsibilities")
