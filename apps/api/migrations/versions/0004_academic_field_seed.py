"""Seed the initial academic-field taxonomy.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-26
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Seed one complete hierarchy and common disciplines."""
    op.execute(
        sa.text(
            """
            WITH category AS (
                INSERT INTO academic_fields (level, name)
                VALUES ('category', 'Computer Science')
                ON CONFLICT DO NOTHING
                RETURNING id
            ),
            category_id AS (
                SELECT id FROM category
                UNION ALL
                SELECT id FROM academic_fields
                WHERE level = 'category' AND name = 'Computer Science'
            ),
            ai AS (
                INSERT INTO academic_fields (parent_id, level, name)
                SELECT id, 'discipline', 'Artificial Intelligence'
                FROM category_id
                ON CONFLICT DO NOTHING
                RETURNING id
            ),
            ai_id AS (
                SELECT id FROM ai
                UNION ALL
                SELECT id FROM academic_fields
                WHERE level = 'discipline'
                  AND name = 'Artificial Intelligence'
                  AND parent_id IN (SELECT id FROM category_id)
            ),
            ml AS (
                INSERT INTO academic_fields (parent_id, level, name)
                SELECT id, 'specialization', 'Machine Learning'
                FROM ai_id
                ON CONFLICT DO NOTHING
                RETURNING id
            ),
            ml_id AS (
                SELECT id FROM ml
                UNION ALL
                SELECT id FROM academic_fields
                WHERE level = 'specialization'
                  AND name = 'Machine Learning'
                  AND parent_id IN (SELECT id FROM ai_id)
            )
            INSERT INTO academic_fields (parent_id, level, name)
            SELECT id, 'sub_specialization', 'Deep Learning'
            FROM ml_id
            ON CONFLICT DO NOTHING
            """
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO academic_fields (parent_id, level, name)
            SELECT parent.id, 'discipline', discipline.name
            FROM academic_fields AS parent
            CROSS JOIN (
                VALUES
                    ('Software Engineering'),
                    ('Data Science'),
                    ('Cybersecurity'),
                    ('Information Technology')
            ) AS discipline(name)
            WHERE parent.level = 'category'
              AND parent.name = 'Computer Science'
            ON CONFLICT DO NOTHING
            """
        )
    )


def downgrade() -> None:
    """Remove seeded taxonomy rows."""
    op.execute(
        sa.text(
            """
            DELETE FROM academic_fields
            WHERE name IN (
                'Deep Learning',
                'Machine Learning',
                'Artificial Intelligence',
                'Software Engineering',
                'Data Science',
                'Cybersecurity',
                'Information Technology',
                'Computer Science'
            )
            """
        )
    )
