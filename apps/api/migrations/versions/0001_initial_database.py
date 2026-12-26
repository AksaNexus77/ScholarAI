"""Create ScholarAI database foundation.

Revision ID: 0001
Revises:
Create Date: 2026-12-26
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_OWNER_TABLES = (
    "users",
    "user_roles",
    "user_sessions",
    "one_time_tokens",
    "student_profiles",
    "academic_records",
    "language_qualifications",
    "skills",
    "experiences",
    "preferred_fields",
    "student_documents",
    "document_versions",
    "eligibility_assessments",
    "scholarship_matches",
    "applications",
    "application_versions",
    "application_fields",
    "application_documents",
    "application_approvals",
    "submission_records",
    "browser_connections",
    "browser_commands",
    "notifications",
    "agent_workflows",
    "agent_tasks",
    "agent_logs",
)


def _enable_owner_rls() -> None:
    for table_name in _OWNER_TABLES:
        column_name = "id" if table_name == "users" else "user_id"
        op.execute(sa.text(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY"))
        op.execute(
            sa.text(
                f"CREATE POLICY {table_name}_owner ON {table_name} FOR ALL "
                f"USING ({column_name} = current_setting('app.user_id', true)::uuid) "
                f"WITH CHECK ({column_name} = current_setting('app.user_id', true)::uuid)"
            )
        )


def _disable_owner_rls() -> None:
    for table_name in reversed(_OWNER_TABLES):
        op.execute(sa.text(f"DROP POLICY IF EXISTS {table_name}_owner ON {table_name}"))
        op.execute(sa.text(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY"))


def _create_database_triggers() -> None:
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION scholar_block_mutation()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'immutable or append-only row';
            END;
            $$ LANGUAGE plpgsql
            """
        )
    )
    for table_name in (
        "application_versions",
        "application_fields",
        "application_documents",
        "agent_logs",
        "audit_logs",
    ):
        trigger_name = f"{table_name}_immutable"
        op.execute(
            sa.text(
                f"CREATE TRIGGER {trigger_name} BEFORE UPDATE OR DELETE ON {table_name} "
                "FOR EACH ROW EXECUTE FUNCTION scholar_block_mutation()"
            )
        )

    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION scholar_check_academic_field_parent_level()
            RETURNS trigger AS $$
            DECLARE parent_level text;
            BEGIN
                IF NEW.parent_id IS NULL THEN
                    IF NEW.level <> 'category' THEN
                        RAISE EXCEPTION 'category requires a null parent';
                    END IF;
                ELSE
                    SELECT level INTO parent_level
                    FROM academic_fields
                    WHERE id = NEW.parent_id;
                    IF parent_level IS NULL THEN
                        RAISE EXCEPTION 'parent academic field does not exist';
                    END IF;
                    IF (NEW.level = 'discipline' AND parent_level <> 'category')
                       OR (NEW.level = 'specialization' AND parent_level <> 'discipline')
                       OR (NEW.level = 'sub_specialization'
                           AND parent_level <> 'specialization') THEN
                        RAISE EXCEPTION 'academic field level does not match parent';
                    END IF;
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql
            """
        )
    )
    op.execute(
        sa.text(
            "CREATE TRIGGER academic_fields_parent_level BEFORE INSERT OR UPDATE "
            "OF parent_id, level ON academic_fields FOR EACH ROW "
            "EXECUTE FUNCTION scholar_check_academic_field_parent_level()"
        )
    )

    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION scholar_application_approval_transition()
            RETURNS trigger AS $$
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'approval rows cannot be deleted';
                END IF;
                IF NEW.id IS DISTINCT FROM OLD.id
                   OR NEW.version_id IS DISTINCT FROM OLD.version_id
                   OR NEW.user_id IS DISTINCT FROM OLD.user_id
                   OR NEW.hash IS DISTINCT FROM OLD.hash
                   OR NEW.expires_at IS DISTINCT FROM OLD.expires_at
                   OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
                    RAISE EXCEPTION 'approval identity fields are immutable';
                END IF;
                IF OLD.consumed_at IS NOT NULL
                   AND NEW.consumed_at IS DISTINCT FROM OLD.consumed_at THEN
                    RAISE EXCEPTION 'consumed_at is single-use';
                END IF;
                IF OLD.voided_at IS NOT NULL
                   AND NEW.voided_at IS DISTINCT FROM OLD.voided_at THEN
                    RAISE EXCEPTION 'voided_at is single-use';
                END IF;
                IF NEW.consumed_at IS NOT NULL AND NEW.voided_at IS NOT NULL THEN
                    RAISE EXCEPTION 'approval cannot be consumed and voided';
                END IF;
                IF NEW.voided_at IS NOT NULL AND NEW.void_reason IS NULL THEN
                    RAISE EXCEPTION 'voided approval requires a reason';
                END IF;
                IF NEW.void_reason IS DISTINCT FROM OLD.void_reason
                   AND OLD.voided_at IS NOT NULL THEN
                    RAISE EXCEPTION 'void_reason is immutable after voiding';
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql
            """
        )
    )
    op.execute(
        sa.text(
            "CREATE TRIGGER application_approvals_transition BEFORE UPDATE OR DELETE "
            "ON application_approvals FOR EACH ROW "
            "EXECUTE FUNCTION scholar_application_approval_transition()"
        )
    )


def _drop_database_triggers() -> None:
    op.execute(
        sa.text("DROP TRIGGER IF EXISTS application_approvals_transition ON application_approvals")
    )
    op.execute(sa.text("DROP TRIGGER IF EXISTS academic_fields_parent_level ON academic_fields"))
    for table_name in (
        "application_versions",
        "application_fields",
        "application_documents",
        "agent_logs",
        "audit_logs",
    ):
        op.execute(sa.text(f"DROP TRIGGER IF EXISTS {table_name}_immutable ON {table_name}"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS scholar_application_approval_transition()"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS scholar_check_academic_field_parent_level()"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS scholar_block_mutation()"))


def upgrade() -> None:
    """Create the initial database schema."""
    # ### commands auto generated by Alembic - please adjust! ###
    op.create_table(
        "academic_fields",
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("level", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(level = 'category' AND parent_id IS NULL) OR "
            "(level != 'category' AND parent_id IS NOT NULL)",
            name=op.f("ck_academic_fields_category_parent_valid"),
        ),
        sa.CheckConstraint(
            "level IN ('category', 'discipline', 'specialization', 'sub_specialization')",
            name=op.f("ck_academic_fields_level_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["academic_fields.id"],
            name=op.f("fk_academic_fields_parent_id_academic_fields"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_academic_fields")),
        sa.UniqueConstraint(
            "parent_id",
            "name",
            name=op.f("uq_academic_fields_parent_id_name"),
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_table(
        "audit_logs",
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column(
            "metadata",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "actor_type IN ('student', 'admin', 'system', 'extension')",
            name=op.f("ck_audit_logs_actor_type_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_table(
        "outbox",
        sa.Column("event", sa.Text(), nullable=False),
        sa.Column(
            "payload",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox")),
    )
    op.create_table(
        "portal_policies",
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("policy", sa.Text(), server_default=sa.text("'unknown'"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "policy IN ('allowed', 'manual_only', 'unknown')",
            name=op.f("ck_portal_policies_policy_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_portal_policies")),
        sa.UniqueConstraint("origin", name=op.f("uq_portal_policies_origin")),
    )
    op.create_table(
        "roles",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("length(trim(name)) > 0", name=op.f("ck_roles_name_not_blank")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("name", name=op.f("uq_roles_name")),
    )
    op.create_table(
        "scholarships",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("organisation", sa.Text(), nullable=False),
        sa.Column("country", sa.Text(), nullable=False),
        sa.Column("degree_level", sa.Text(), server_default=sa.text("'masters'"), nullable=False),
        sa.Column("official_url", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "degree_level = 'masters'", name=op.f("ck_scholarships_degree_level_masters")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scholarships")),
        sa.UniqueConstraint("organisation", "name", name=op.f("uq_scholarships_organisation_name")),
    )
    op.create_table(
        "users",
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column(
            "status", sa.Text(), server_default=sa.text("'pending_verification'"), nullable=False
        ),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending_verification', 'active', 'disabled', 'deletion_pending')",
            name=op.f("ck_users_status_valid"),
        ),
        sa.CheckConstraint("length(trim(email)) > 0", name=op.f("ck_users_email_not_blank")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_table(
        "academic_records",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("level", sa.Text(), nullable=False),
        sa.Column("institution", sa.Text(), nullable=True),
        sa.Column("department", sa.Text(), nullable=True),
        sa.Column("major", sa.Text(), nullable=True),
        sa.Column("grade", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column("scale", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "level IN ('bachelors', 'masters', 'other')",
            name=op.f("ck_academic_records_level_valid"),
        ),
        sa.CheckConstraint(
            "(grade IS NULL AND scale IS NULL) OR "
            "(grade IS NOT NULL AND scale IS NOT NULL AND grade >= 0 "
            "AND scale > 0 AND grade <= scale)",
            name=op.f("ck_academic_records_grade_scale_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_academic_records_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_academic_records")),
    )
    op.create_table(
        "agent_workflows",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("tokens", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "cost", sa.Numeric(precision=12, scale=6), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'waiting_human', 'succeeded', 'failed', 'cancelled')",
            name=op.f("ck_agent_workflows_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_agent_workflows_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_workflows")),
        sa.UniqueConstraint("id", "user_id", name=op.f("uq_agent_workflows_id_user_id")),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name=op.f("uq_agent_workflows_user_id_idempotency_key")
        ),
    )
    op.create_table(
        "browser_connections",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "device",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_browser_connections_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_browser_connections")),
        sa.UniqueConstraint("id", "user_id", name=op.f("uq_browser_connections_id_user_id")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_browser_connections_token_hash")),
    )
    op.create_table(
        "experiences",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("organisation", sa.Text(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('work', 'internship', 'project', 'leadership', "
            "'volunteer', 'publication', 'award', 'other')",
            name=op.f("ck_experiences_kind_valid"),
        ),
        sa.CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name=op.f("ck_experiences_date_range_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_experiences_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_experiences")),
    )
    op.create_table(
        "notifications",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "ref",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dedupe_key", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('new_match', 'missing_document', 'missing_information', "
            "'deadline_upcoming', 'application_update', 'ready_for_approval', "
            "'browser_connection_problem')",
            name=op.f("ck_notifications_kind_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_notifications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint(
            "user_id", "dedupe_key", name=op.f("uq_notifications_user_id_dedupe_key")
        ),
    )
    op.create_table(
        "one_time_tokens",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "purpose IN ('email_verification', 'password_reset')",
            name=op.f("ck_one_time_tokens_purpose_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_one_time_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_one_time_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_one_time_tokens_token_hash")),
    )
    op.create_table(
        "preferred_fields",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("field_id", sa.Uuid(), nullable=True),
        sa.Column("custom_text", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(field_id IS NOT NULL) <> (custom_text IS NOT NULL)",
            name=op.f("ck_preferred_fields_exactly_one_field_choice"),
        ),
        sa.ForeignKeyConstraint(
            ["field_id"],
            ["academic_fields.id"],
            name=op.f("fk_preferred_fields_field_id_academic_fields"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_preferred_fields_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_preferred_fields")),
    )
    op.create_table(
        "scholarship_cycles",
        sa.Column("scholarship_id", sa.Uuid(), nullable=False),
        sa.Column("intake", sa.Text(), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.Text(), nullable=False),
        sa.Column("apply_url", sa.Text(), nullable=True),
        sa.Column(
            "funding_status",
            sa.Text(),
            server_default=sa.text("'source_unavailable'"),
            nullable=False,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revision", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "funding_status <> 'verified_fully_funded' OR verified_at IS NOT NULL",
            name=op.f("ck_scholarship_cycles_verified_funding_has_timestamp"),
        ),
        sa.CheckConstraint(
            "funding_status IN ('verified_fully_funded', "
            "'funding_needs_verification', 'not_fully_funded', "
            "'source_unavailable', 'deadline_expired')",
            name=op.f("ck_scholarship_cycles_funding_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["scholarship_id"],
            ["scholarships.id"],
            name=op.f("fk_scholarship_cycles_scholarship_id_scholarships"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scholarship_cycles")),
        sa.UniqueConstraint(
            "scholarship_id", "intake", name=op.f("uq_scholarship_cycles_scholarship_id_intake")
        ),
    )
    op.create_table(
        "scholarship_fields",
        sa.Column("scholarship_id", sa.Uuid(), nullable=False),
        sa.Column("field_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["field_id"],
            ["academic_fields.id"],
            name=op.f("fk_scholarship_fields_field_id_academic_fields"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["scholarship_id"],
            ["scholarships.id"],
            name=op.f("fk_scholarship_fields_scholarship_id_scholarships"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scholarship_fields")),
        sa.UniqueConstraint(
            "scholarship_id", "field_id", name=op.f("uq_scholarship_fields_scholarship_id_field_id")
        ),
    )
    op.create_table(
        "skills",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_skills_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_skills")),
        sa.UniqueConstraint("user_id", "name", name=op.f("uq_skills_user_id_name")),
    )
    op.create_table(
        "student_documents",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("current_version_id", sa.Uuid(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "category IN ('academic_document', 'degree_certificate', "
            "'transcript', 'enrollment_certificate', 'language_certificate', "
            "'passport_identity', 'cv_resume', 'motivation_letter', "
            "'statement_of_purpose', 'recommendation_letter', 'research_paper', "
            "'research_proposal', 'publication', 'award_honor', "
            "'internship_employment_certificate', 'other_supporting_document')",
            name=op.f("ck_student_documents_category_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_student_documents_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_documents")),
        sa.UniqueConstraint("id", "user_id", name=op.f("uq_student_documents_id_user_id")),
    )
    op.create_table(
        "student_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("nationality", sa.Text(), nullable=True),
        sa.Column("residence", sa.Text(), nullable=True),
        sa.Column(
            "contact",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("dob", sa.Date(), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("research_interests", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_student_profiles_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_profiles")),
        sa.UniqueConstraint("user_id", name=op.f("uq_student_profiles_user_id")),
    )
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name=op.f("fk_user_roles_role_id_roles"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_roles_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_roles")),
        sa.UniqueConstraint("user_id", "role_id", name=op.f("uq_user_roles_user_id_role_id")),
    )
    op.create_table(
        "user_sessions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_user_sessions_token_hash")),
    )
    op.create_table(
        "agent_tasks",
        sa.Column("workflow_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("agent", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("tokens", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "cost", sa.Numeric(precision=12, scale=6), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'waiting_human', 'succeeded', 'failed', 'cancelled')",
            name=op.f("ck_agent_tasks_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_agent_tasks_user_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["workflow_id", "user_id"],
            ["agent_workflows.id", "agent_workflows.user_id"],
            name=op.f("fk_agent_tasks_workflow_id_user_id_agent_workflows"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_tasks")),
        sa.UniqueConstraint("id", "user_id", name=op.f("uq_agent_tasks_id_user_id")),
        sa.UniqueConstraint(
            "workflow_id",
            "idempotency_key",
            name=op.f("uq_agent_tasks_workflow_id_idempotency_key"),
        ),
    )
    op.create_table(
        "applications",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("cycle_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'discovered'"), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('discovered', 'verified', 'matched', 'preparing', "
            "'missing_information', 'ready_for_review', 'awaiting_approval', "
            "'submitted', 'submission_unconfirmed', 'under_review', "
            "'accepted', 'rejected')",
            name=op.f("ck_applications_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["cycle_id"],
            ["scholarship_cycles.id"],
            name=op.f("fk_applications_cycle_id_scholarship_cycles"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_applications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_applications")),
        sa.UniqueConstraint("id", "user_id", name=op.f("uq_applications_id_user_id")),
        sa.UniqueConstraint("user_id", "cycle_id", name=op.f("uq_applications_user_id_cycle_id")),
    )
    op.create_table(
        "document_versions",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=True),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("sha256", sa.CHAR(length=64), nullable=False),
        sa.Column("mime", sa.Text(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column(
            "extracted",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("scan_state", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "scan_state IN ('pending', 'scanning', 'clean', 'infected', 'failed')",
            name=op.f("ck_document_versions_scan_state_valid"),
        ),
        sa.CheckConstraint("length(sha256) = 64", name=op.f("ck_document_versions_sha256_length")),
        sa.CheckConstraint("number > 0", name=op.f("ck_document_versions_number_positive")),
        sa.CheckConstraint("size > 0", name=op.f("ck_document_versions_size_positive")),
        sa.ForeignKeyConstraint(
            ["document_id", "user_id"],
            ["student_documents.id", "student_documents.user_id"],
            name=op.f("fk_document_versions_document_id_user_id_student_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_document_versions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_versions")),
        sa.UniqueConstraint(
            "document_id", "number", name=op.f("uq_document_versions_document_id_number")
        ),
        sa.UniqueConstraint("id", "user_id", name=op.f("uq_document_versions_id_user_id")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_document_versions_storage_key")),
    )
    op.create_foreign_key(
        op.f("fk_student_documents_current_version_id_user_id_document_versions"),
        "student_documents",
        "document_versions",
        ["current_version_id", "user_id"],
        ["id", "user_id"],
        ondelete="SET NULL",
        initially="DEFERRED",
        deferrable=True,
    )
    op.create_table(
        "eligibility_assessments",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("cycle_id", sa.Uuid(), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column(
            "criteria",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("input_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "result IN ('eligible', 'ineligible', 'unknown')",
            name=op.f("ck_eligibility_assessments_result_valid"),
        ),
        sa.CheckConstraint(
            "length(input_hash) = 64", name=op.f("ck_eligibility_assessments_input_hash_length")
        ),
        sa.ForeignKeyConstraint(
            ["cycle_id"],
            ["scholarship_cycles.id"],
            name=op.f("fk_eligibility_assessments_cycle_id_scholarship_cycles"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_eligibility_assessments_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eligibility_assessments")),
        sa.UniqueConstraint("id", "user_id", name=op.f("uq_eligibility_assessments_id_user_id")),
    )
    op.create_table(
        "language_qualifications",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("test", sa.Text(), nullable=False),
        sa.Column(
            "scores",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("taken_on", sa.Date(), nullable=True),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "test IN ('ielts', 'toefl', 'pte', 'duolingo', 'other')",
            name=op.f("ck_language_qualifications_test_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id", "user_id"],
            ["student_documents.id", "student_documents.user_id"],
            name=op.f("fk_language_qualifications_document_id_user_id_student_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_language_qualifications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_language_qualifications")),
    )
    op.create_table(
        "scholarship_sources",
        sa.Column("cycle_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("official", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("snapshot_key", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["cycle_id"],
            ["scholarship_cycles.id"],
            name=op.f("fk_scholarship_sources_cycle_id_scholarship_cycles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scholarship_sources")),
    )
    op.create_table(
        "agent_logs",
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("level", sa.Text(), nullable=False),
        sa.Column("event", sa.Text(), nullable=False),
        sa.Column(
            "data",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("tokens", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "cost", sa.Numeric(precision=12, scale=6), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["task_id", "user_id"],
            ["agent_tasks.id", "agent_tasks.user_id"],
            name=op.f("fk_agent_logs_task_id_user_id_agent_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_agent_logs_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_logs")),
    )
    op.create_table(
        "application_versions",
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("hash", sa.CHAR(length=64), nullable=False),
        sa.Column(
            "destination",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("length(hash) = 64", name=op.f("ck_application_versions_hash_length")),
        sa.CheckConstraint("number > 0", name=op.f("ck_application_versions_number_positive")),
        sa.ForeignKeyConstraint(
            ["application_id", "user_id"],
            ["applications.id", "applications.user_id"],
            name=op.f("fk_application_versions_application_id_user_id_applications"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_application_versions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_application_versions")),
        sa.UniqueConstraint(
            "application_id", "number", name=op.f("uq_application_versions_application_id_number")
        ),
        sa.UniqueConstraint("id", "user_id", name=op.f("uq_application_versions_id_user_id")),
    )
    op.create_table(
        "browser_commands",
        sa.Column("connection_id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "payload",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("state", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('inspect', 'fill', 'select', 'attach', 'next', 'readback', 'submit')",
            name=op.f("ck_browser_commands_kind_valid"),
        ),
        sa.CheckConstraint(
            "state IN ('pending', 'delivered', 'completed', 'failed', 'expired', 'cancelled')",
            name=op.f("ck_browser_commands_state_valid"),
        ),
        sa.CheckConstraint("seq > 0", name=op.f("ck_browser_commands_seq_positive")),
        sa.ForeignKeyConstraint(
            ["application_id", "user_id"],
            ["applications.id", "applications.user_id"],
            name=op.f("fk_browser_commands_application_id_user_id_applications"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["connection_id", "user_id"],
            ["browser_connections.id", "browser_connections.user_id"],
            name=op.f("fk_browser_commands_connection_id_user_id_browser_connections"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_browser_commands_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_browser_commands")),
        sa.UniqueConstraint(
            "application_id", "seq", name=op.f("uq_browser_commands_application_id_seq")
        ),
    )
    op.create_table(
        "scholarship_claims",
        sa.Column("cycle_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "value",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(trim(quote)) > 0", name=op.f("ck_scholarship_claims_quote_not_blank")
        ),
        sa.ForeignKeyConstraint(
            ["cycle_id"],
            ["scholarship_cycles.id"],
            name=op.f("fk_scholarship_claims_cycle_id_scholarship_cycles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["scholarship_sources.id"],
            name=op.f("fk_scholarship_claims_source_id_scholarship_sources"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scholarship_claims")),
    )
    op.create_table(
        "scholarship_matches",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("score", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column(
            "reasons",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "score >= 0 AND score <= 100", name=op.f("ck_scholarship_matches_score_range")
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id", "user_id"],
            ["eligibility_assessments.id", "eligibility_assessments.user_id"],
            name=op.f("fk_scholarship_matches_assessment_id_user_id_eligibility_assessments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_scholarship_matches_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scholarship_matches")),
        sa.UniqueConstraint(
            "user_id", "assessment_id", name=op.f("uq_scholarship_matches_user_id_assessment_id")
        ),
    )
    op.create_table(
        "application_approvals",
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("hash", sa.CHAR(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("void_reason", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_application_approvals_expiry_after_created")
        ),
        sa.CheckConstraint("length(hash) = 64", name=op.f("ck_application_approvals_hash_length")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_application_approvals_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["version_id", "user_id"],
            ["application_versions.id", "application_versions.user_id"],
            name=op.f("fk_application_approvals_version_id_user_id_application_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_application_approvals")),
        sa.UniqueConstraint("id", "user_id", name=op.f("uq_application_approvals_id_user_id")),
    )
    op.create_table(
        "application_fields",
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column(
            "value",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "origin IN ('profile', 'ai_draft', 'student_edited', 'system')",
            name=op.f("ck_application_fields_origin_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_application_fields_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["version_id", "user_id"],
            ["application_versions.id", "application_versions.user_id"],
            name=op.f("fk_application_fields_version_id_user_id_application_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_application_fields")),
        sa.UniqueConstraint("version_id", "key", name=op.f("uq_application_fields_version_id_key")),
    )
    op.create_table(
        "scholarship_funding",
        sa.Column("cycle_id", sa.Uuid(), nullable=False),
        sa.Column("benefit", sa.Text(), nullable=False),
        sa.Column("coverage", sa.Text(), nullable=True),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("currency", sa.Text(), nullable=True),
        sa.Column("claim_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(amount IS NULL AND currency IS NULL) OR "
            "(amount IS NOT NULL AND currency IS NOT NULL)",
            name=op.f("ck_scholarship_funding_amount_currency_pair"),
        ),
        sa.ForeignKeyConstraint(
            ["claim_id"],
            ["scholarship_claims.id"],
            name=op.f("fk_scholarship_funding_claim_id_scholarship_claims"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["cycle_id"],
            ["scholarship_cycles.id"],
            name=op.f("fk_scholarship_funding_cycle_id_scholarship_cycles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scholarship_funding")),
        sa.UniqueConstraint(
            "cycle_id", "benefit", name=op.f("uq_scholarship_funding_cycle_id_benefit")
        ),
    )
    op.create_table(
        "scholarship_requirements",
        sa.Column("cycle_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "rule",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("mandatory", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('eligibility', 'nationality', 'language', 'documents')",
            name=op.f("ck_scholarship_requirements_kind_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["claim_id"],
            ["scholarship_claims.id"],
            name=op.f("fk_scholarship_requirements_claim_id_scholarship_claims"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["cycle_id"],
            ["scholarship_cycles.id"],
            name=op.f("fk_scholarship_requirements_cycle_id_scholarship_cycles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scholarship_requirements")),
    )
    op.create_table(
        "application_documents",
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("document_version_id", sa.Uuid(), nullable=False),
        sa.Column("requirement_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["document_version_id", "user_id"],
            ["document_versions.id", "document_versions.user_id"],
            name=op.f("fk_application_documents_document_version_id_user_id_document_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requirement_id"],
            ["scholarship_requirements.id"],
            name=op.f("fk_application_documents_requirement_id_scholarship_requirements"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_application_documents_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["version_id", "user_id"],
            ["application_versions.id", "application_versions.user_id"],
            name=op.f("fk_application_documents_version_id_user_id_application_versions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_application_documents")),
        sa.UniqueConstraint(
            "version_id",
            "document_version_id",
            "requirement_id",
            name=op.f("uq_application_documents_version_id_document_version_id_requirement_id"),
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_table(
        "submission_records",
        sa.Column("approval_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("reference", sa.Text(), nullable=True),
        sa.Column("receipt_key", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "state IN ('confirmed', 'unconfirmed')", name=op.f("ck_submission_records_state_valid")
        ),
        sa.ForeignKeyConstraint(
            ["approval_id", "user_id"],
            ["application_approvals.id", "application_approvals.user_id"],
            name=op.f("fk_submission_records_approval_id_user_id_application_approvals"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_submission_records_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_submission_records")),
        sa.UniqueConstraint("approval_id", name=op.f("uq_submission_records_approval_id")),
    )
    op.create_index("ix_academic_fields_parent_id", "academic_fields", ["parent_id"], unique=False)
    op.create_index("ix_audit_logs_created", "audit_logs", ["created_at"], unique=False)
    op.create_index(
        "ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"], unique=False
    )
    op.create_index(
        "ix_audit_logs_actor_created", "audit_logs", ["actor_id", "created_at"], unique=False
    )
    op.create_index(
        "ix_outbox_unpublished",
        "outbox",
        ["published_at"],
        unique=False,
        postgresql_where=sa.text("published_at IS NULL"),
    )
    op.create_index(
        "uq_users_email_lower", "users", [sa.literal_column("lower(email)")], unique=True
    )
    op.create_index("ix_academic_records_user_id", "academic_records", ["user_id"], unique=False)
    op.create_index(
        "ix_agent_workflows_status_created",
        "agent_workflows",
        ["status", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_browser_connections_user_id", "browser_connections", ["user_id"], unique=False
    )
    op.create_index("ix_experiences_user_kind", "experiences", ["user_id", "kind"], unique=False)
    op.create_index(
        "ix_notifications_user_read_created",
        "notifications",
        ["user_id", "read_at", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_one_time_tokens_user_id_purpose_expires_at",
        "one_time_tokens",
        ["user_id", "purpose", "expires_at"],
        unique=False,
    )
    op.create_index(
        "uq_preferred_fields_user_field",
        "preferred_fields",
        ["user_id", "field_id"],
        unique=True,
        postgresql_where=sa.text("field_id IS NOT NULL"),
    )
    op.create_index(
        "uq_preferred_fields_user_custom_lower",
        "preferred_fields",
        ["user_id", sa.literal_column("lower(custom_text)")],
        unique=True,
        postgresql_where=sa.text("custom_text IS NOT NULL"),
    )
    op.create_index(
        "ix_scholarship_cycles_funding_deadline",
        "scholarship_cycles",
        ["funding_status", "deadline_at"],
        unique=False,
    )
    op.create_index(
        "ix_scholarship_cycles_deadline", "scholarship_cycles", ["deadline_at"], unique=False
    )
    op.create_index(
        "ix_student_documents_user_category",
        "student_documents",
        ["user_id", "category"],
        unique=False,
    )
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"], unique=False)
    op.create_index(
        "ix_user_sessions_user_id_revoked_at",
        "user_sessions",
        ["user_id", "revoked_at"],
        unique=False,
    )
    op.create_index(
        "ix_agent_tasks_status_created", "agent_tasks", ["status", "created_at"], unique=False
    )
    op.create_index(
        "ix_applications_user_status", "applications", ["user_id", "status"], unique=False
    )
    op.create_index(
        "ix_document_versions_user_expires",
        "document_versions",
        ["user_id", "expires_on"],
        unique=False,
    )
    op.create_index(
        "ix_eligibility_assessments_user_cycle",
        "eligibility_assessments",
        ["user_id", "cycle_id"],
        unique=False,
    )
    op.create_index(
        "ix_language_qualifications_user_expires",
        "language_qualifications",
        ["user_id", "expires_on"],
        unique=False,
    )
    op.create_index(
        "ix_scholarship_sources_cycle_id", "scholarship_sources", ["cycle_id"], unique=False
    )
    op.create_index(
        "ix_agent_logs_task_created", "agent_logs", ["task_id", "created_at"], unique=False
    )
    op.create_index(
        "ix_application_versions_application_number",
        "application_versions",
        ["application_id", "number"],
        unique=False,
    )
    op.create_index(
        "ix_browser_commands_connection_state_seq",
        "browser_commands",
        ["connection_id", "state", "seq"],
        unique=False,
    )
    op.create_index(
        "ix_scholarship_claims_cycle_kind", "scholarship_claims", ["cycle_id", "kind"], unique=False
    )
    op.create_index(
        "ix_scholarship_matches_user_score",
        "scholarship_matches",
        ["user_id", sa.literal_column("score DESC")],
        unique=False,
    )
    op.create_index(
        "uq_application_approvals_live_version",
        "application_approvals",
        ["version_id"],
        unique=True,
        postgresql_where=sa.text("consumed_at IS NULL AND voided_at IS NULL"),
    )
    op.create_index(
        "ix_application_approvals_user_created",
        "application_approvals",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_scholarship_requirements_cycle_id",
        "scholarship_requirements",
        ["cycle_id"],
        unique=False,
    )
    op.create_index(
        "ix_submission_records_user_created",
        "submission_records",
        ["user_id", "created_at"],
        unique=False,
    )
    # ### end Alembic commands ###

    op.execute(
        sa.text(
            "ALTER TABLE application_approvals ADD CONSTRAINT "
            "ck_application_approvals_expiry_within_24h "
            "CHECK (expires_at > created_at AND expires_at <= "
            "created_at + interval '24 hours')"
        )
    )
    op.execute(sa.text("REVOKE UPDATE, DELETE ON TABLE audit_logs FROM scholar_app"))
    _enable_owner_rls()
    _create_database_triggers()


def downgrade() -> None:
    """Drop the initial database schema."""
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_constraint(
        op.f("fk_student_documents_current_version_id_user_id_document_versions"),
        "student_documents",
        type_="foreignkey",
    )
    _drop_database_triggers()
    _disable_owner_rls()
    op.execute(sa.text("GRANT UPDATE, DELETE ON TABLE audit_logs TO scholar_app"))
    op.execute(
        sa.text(
            "ALTER TABLE application_approvals DROP CONSTRAINT "
            "ck_application_approvals_expiry_within_24h"
        )
    )
    op.drop_index("ix_academic_fields_parent_id", table_name="academic_fields")
    op.drop_index("ix_audit_logs_created", table_name="audit_logs")
    op.drop_index("ix_audit_logs_entity", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_created", table_name="audit_logs")
    op.drop_index(
        "ix_outbox_unpublished",
        table_name="outbox",
        postgresql_where=sa.text("published_at IS NULL"),
    )
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_index("ix_academic_records_user_id", table_name="academic_records")
    op.drop_index("ix_agent_workflows_status_created", table_name="agent_workflows")
    op.drop_index("ix_browser_connections_user_id", table_name="browser_connections")
    op.drop_index("ix_experiences_user_kind", table_name="experiences")
    op.drop_index("ix_notifications_user_read_created", table_name="notifications")
    op.drop_index("ix_one_time_tokens_user_id_purpose_expires_at", table_name="one_time_tokens")
    op.drop_index(
        "uq_preferred_fields_user_field",
        table_name="preferred_fields",
        postgresql_where=sa.text("field_id IS NOT NULL"),
    )
    op.drop_index(
        "uq_preferred_fields_user_custom_lower",
        table_name="preferred_fields",
        postgresql_where=sa.text("custom_text IS NOT NULL"),
    )
    op.drop_index("ix_scholarship_cycles_funding_deadline", table_name="scholarship_cycles")
    op.drop_index("ix_scholarship_cycles_deadline", table_name="scholarship_cycles")
    op.drop_index("ix_student_documents_user_category", table_name="student_documents")
    op.drop_index("ix_user_roles_role_id", table_name="user_roles")
    op.drop_index("ix_user_sessions_user_id_revoked_at", table_name="user_sessions")
    op.drop_index("ix_agent_tasks_status_created", table_name="agent_tasks")
    op.drop_index("ix_applications_user_status", table_name="applications")
    op.drop_index("ix_document_versions_user_expires", table_name="document_versions")
    op.drop_index("ix_eligibility_assessments_user_cycle", table_name="eligibility_assessments")
    op.drop_index("ix_language_qualifications_user_expires", table_name="language_qualifications")
    op.drop_index("ix_scholarship_sources_cycle_id", table_name="scholarship_sources")
    op.drop_index("ix_agent_logs_task_created", table_name="agent_logs")
    op.drop_index("ix_application_versions_application_number", table_name="application_versions")
    op.drop_index("ix_browser_commands_connection_state_seq", table_name="browser_commands")
    op.drop_index("ix_scholarship_claims_cycle_kind", table_name="scholarship_claims")
    op.drop_index("ix_scholarship_matches_user_score", table_name="scholarship_matches")
    op.drop_index(
        "uq_application_approvals_live_version",
        table_name="application_approvals",
        postgresql_where=sa.text("consumed_at IS NULL AND voided_at IS NULL"),
    )
    op.drop_index("ix_application_approvals_user_created", table_name="application_approvals")
    op.drop_index("ix_scholarship_requirements_cycle_id", table_name="scholarship_requirements")
    op.drop_index("ix_submission_records_user_created", table_name="submission_records")
    op.drop_table("submission_records")
    op.drop_table("application_documents")
    op.drop_table("scholarship_requirements")
    op.drop_table("scholarship_funding")
    op.drop_table("application_fields")
    op.drop_table("application_approvals")
    op.drop_table("scholarship_matches")
    op.drop_table("scholarship_claims")
    op.drop_table("browser_commands")
    op.drop_table("application_versions")
    op.drop_table("agent_logs")
    op.drop_table("scholarship_sources")
    op.drop_table("language_qualifications")
    op.drop_table("eligibility_assessments")
    op.drop_table("document_versions")
    op.drop_table("applications")
    op.drop_table("agent_tasks")
    op.drop_table("user_sessions")
    op.drop_table("user_roles")
    op.drop_table("student_profiles")
    op.drop_table("student_documents")
    op.drop_table("skills")
    op.drop_table("scholarship_fields")
    op.drop_table("scholarship_cycles")
    op.drop_table("preferred_fields")
    op.drop_table("one_time_tokens")
    op.drop_table("notifications")
    op.drop_table("experiences")
    op.drop_table("browser_connections")
    op.drop_table("agent_workflows")
    op.drop_table("academic_records")
    op.drop_table("users")
    op.drop_table("scholarships")
    op.drop_table("roles")
    op.drop_table("portal_policies")
    op.drop_table("outbox")
    op.drop_table("audit_logs")
    op.drop_table("academic_fields")
    # ### end Alembic commands ###
