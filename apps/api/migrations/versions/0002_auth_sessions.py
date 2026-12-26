"""Add authentication session lifecycle and security-definer lookups.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-26
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _create_auth_functions() -> None:
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION auth_register_user(
                p_email text,
                p_password_hash text
            )
            RETURNS uuid
            LANGUAGE plpgsql
            SECURITY DEFINER
            SET search_path = pg_catalog, public
            AS $$
            DECLARE
                v_user_id uuid;
                v_student_role_id uuid;
            BEGIN
                INSERT INTO users (email, password_hash, status)
                VALUES (lower(trim(p_email)), p_password_hash, 'pending_verification')
                RETURNING id INTO v_user_id;

                INSERT INTO roles (name, description)
                VALUES ('student', 'Student account')
                ON CONFLICT (name) DO NOTHING;

                SELECT id INTO v_student_role_id
                FROM roles
                WHERE name = 'student';

                INSERT INTO user_roles (user_id, role_id)
                VALUES (v_user_id, v_student_role_id);
                RETURN v_user_id;
            END;
            $$;
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION auth_lookup_login(p_email text)
            RETURNS TABLE(
                user_id uuid,
                password_hash text,
                status text,
                email_verified_at timestamptz
            )
            LANGUAGE sql
            SECURITY DEFINER
            SET search_path = pg_catalog, public
            AS $$
                SELECT id, password_hash, status, email_verified_at
                FROM users
                WHERE lower(email) = lower(trim(p_email))
            $$;
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION auth_lookup_user_id(p_email text)
            RETURNS uuid
            LANGUAGE sql
            SECURITY DEFINER
            SET search_path = pg_catalog, public
            AS $$
                SELECT id
                FROM users
                WHERE lower(email) = lower(trim(p_email))
            $$;
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION auth_lookup_access_session(p_token_hash text)
            RETURNS uuid
            LANGUAGE sql
            SECURITY DEFINER
            SET search_path = pg_catalog, public
            AS $$
                SELECT user_id
                FROM user_sessions
                WHERE token_hash = p_token_hash
                  AND revoked_at IS NULL
                  AND expires_at > now()
                  AND idle_expires_at > now()
                  AND absolute_expires_at > now()
            $$;
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION auth_lookup_refresh_session(p_token_hash text)
            RETURNS TABLE(user_id uuid, session_id uuid, replay boolean)
            LANGUAGE sql
            SECURITY DEFINER
            SET search_path = pg_catalog, public
            AS $$
                SELECT user_id, id AS session_id, false AS replay
                FROM user_sessions
                WHERE refresh_token_hash = p_token_hash
                  AND revoked_at IS NULL
                  AND refresh_expires_at > now()
                  AND idle_expires_at > now()
                  AND absolute_expires_at > now()
                UNION ALL
                SELECT user_id, id AS session_id, true AS replay
                FROM user_sessions
                WHERE previous_refresh_hash = p_token_hash
                  AND refresh_token_hash IS DISTINCT FROM p_token_hash
                  AND revoked_at IS NULL
                  AND absolute_expires_at > now()
            $$;
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION auth_lookup_one_time_token(
                p_purpose text,
                p_token_hash text
            )
            RETURNS uuid
            LANGUAGE sql
            SECURITY DEFINER
            SET search_path = pg_catalog, public
            AS $$
                SELECT user_id
                FROM one_time_tokens
                WHERE purpose = p_purpose
                  AND token_hash = p_token_hash
                  AND consumed_at IS NULL
                  AND expires_at > now()
            $$;
            """
        )
    )

    for function_name in (
        "auth_register_user(text,text)",
        "auth_lookup_login(text)",
        "auth_lookup_user_id(text)",
        "auth_lookup_access_session(text)",
        "auth_lookup_refresh_session(text)",
        "auth_lookup_one_time_token(text,text)",
    ):
        op.execute(sa.text(f"REVOKE ALL ON FUNCTION {function_name} FROM PUBLIC"))
        op.execute(sa.text(f"GRANT EXECUTE ON FUNCTION {function_name} TO scholar_app"))


def _drop_auth_functions() -> None:
    for function_name in (
        "auth_lookup_one_time_token(text,text)",
        "auth_lookup_refresh_session(text)",
        "auth_lookup_access_session(text)",
        "auth_lookup_user_id(text)",
        "auth_lookup_login(text)",
        "auth_register_user(text,text)",
    ):
        op.execute(sa.text(f"DROP FUNCTION IF EXISTS {function_name}"))


def upgrade() -> None:
    """Add opaque access/refresh session lifecycle fields and auth lookups."""
    op.add_column("user_sessions", sa.Column("refresh_token_hash", sa.Text(), nullable=True))
    op.add_column("user_sessions", sa.Column("csrf_token_hash", sa.Text(), nullable=True))
    op.add_column(
        "user_sessions",
        sa.Column("refresh_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "user_sessions",
        sa.Column("idle_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "user_sessions",
        sa.Column("absolute_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "user_sessions",
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "user_sessions",
        sa.Column("reauthenticated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "user_sessions",
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("user_sessions", sa.Column("previous_refresh_hash", sa.Text(), nullable=True))
    op.create_index(
        "ix_user_sessions_refresh_hash",
        "user_sessions",
        ["refresh_token_hash"],
        unique=True,
    )
    op.execute(
        sa.text(
            "INSERT INTO roles (name, description) VALUES "
            "('student', 'Student account'), ('admin', 'Administrator account') "
            "ON CONFLICT (name) DO NOTHING"
        )
    )
    _create_auth_functions()


def downgrade() -> None:
    """Remove authentication session lifecycle fields and lookups."""
    _drop_auth_functions()
    op.execute(
        sa.text(
            "DELETE FROM roles WHERE name IN ('student', 'admin') "
            "AND NOT EXISTS (SELECT 1 FROM user_roles WHERE user_roles.role_id = roles.id)"
        )
    )
    op.drop_index("ix_user_sessions_refresh_hash", table_name="user_sessions")
    op.drop_column("user_sessions", "previous_refresh_hash")
    op.drop_column("user_sessions", "rotated_at")
    op.drop_column("user_sessions", "reauthenticated_at")
    op.drop_column("user_sessions", "last_seen_at")
    op.drop_column("user_sessions", "absolute_expires_at")
    op.drop_column("user_sessions", "idle_expires_at")
    op.drop_column("user_sessions", "refresh_expires_at")
    op.drop_column("user_sessions", "csrf_token_hash")
    op.drop_column("user_sessions", "refresh_token_hash")
