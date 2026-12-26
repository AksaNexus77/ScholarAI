"""Expand academic records for study periods and grading systems.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add flexible academic-record metadata."""
    op.add_column("academic_records", sa.Column("qualification", sa.Text(), nullable=True))
    op.add_column(
        "academic_records",
        sa.Column(
            "grading_system",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'custom'"),
        ),
    )
    op.add_column("academic_records", sa.Column("grade_label", sa.Text(), nullable=True))
    op.add_column("academic_records", sa.Column("start_date", sa.Date(), nullable=True))
    op.add_column("academic_records", sa.Column("end_date", sa.Date(), nullable=True))
    op.add_column(
        "academic_records",
        sa.Column(
            "graduation_status",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'in_progress'"),
        ),
    )
    op.add_column(
        "academic_records",
        sa.Column(
            "achievements",
            sa.JSON().with_variant(
                postgresql.JSONB(astext_type=sa.Text()),
                "postgresql",
            ),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_academic_records_grading_system_valid",
        "academic_records",
        "grading_system IN ('gpa', 'percentage', 'letter', 'custom')",
    )
    op.create_check_constraint(
        "ck_academic_records_graduation_status_valid",
        "academic_records",
        "graduation_status IN ('in_progress', 'graduated', 'withdrawn', 'other')",
    )
    op.create_check_constraint(
        "ck_academic_records_study_date_range_valid",
        "academic_records",
        "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
    )


def downgrade() -> None:
    """Remove flexible academic-record metadata."""
    op.drop_constraint(
        "ck_academic_records_study_date_range_valid",
        "academic_records",
        type_="check",
    )
    op.drop_constraint(
        "ck_academic_records_graduation_status_valid",
        "academic_records",
        type_="check",
    )
    op.drop_constraint(
        "ck_academic_records_grading_system_valid",
        "academic_records",
        type_="check",
    )
    op.drop_column("academic_records", "achievements")
    op.drop_column("academic_records", "graduation_status")
    op.drop_column("academic_records", "end_date")
    op.drop_column("academic_records", "start_date")
    op.drop_column("academic_records", "grade_label")
    op.drop_column("academic_records", "grading_system")
    op.drop_column("academic_records", "qualification")
