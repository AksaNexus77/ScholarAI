"""Portable SQLAlchemy metadata and ownership schema tests."""

from __future__ import annotations

import importlib
from decimal import Decimal

from sqlalchemy import Numeric, create_engine

from scholar.core.db import Base

MODEL_MODULES = (
    "identity",
    "profiles",
    "documents",
    "scholarships",
    "assessment",
    "applications",
    "browser",
    "notifications",
    "ai",
    "audit",
    "admin",
)


def _load_models() -> None:
    for module_name in MODEL_MODULES:
        importlib.import_module(f"scholar.modules.{module_name}.infrastructure.models")
    importlib.import_module(
        "scholar.modules.scholarships.infrastructure.discovery_models"
    )
    importlib.import_module("scholar.modules.scholarships.infrastructure.models")
OWNER_TABLES = {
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
}


def _load_models() -> None:
    for module_name in MODEL_MODULES:
        importlib.import_module(f"scholar.modules.{module_name}.infrastructure.models")


def test_metadata_creates_a_portable_schema() -> None:
    _load_models()
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    assert len(Base.metadata.tables) == 43
    assert set(Base.metadata.tables) == (
        {
            "roles",
            "users",
            "user_roles",
            "user_sessions",
            "one_time_tokens",
            "student_profiles",
            "academic_records",
            "language_qualifications",
            "skills",
            "experiences",
            "academic_fields",
            "preferred_fields",
            "student_documents",
            "document_versions",
            "scholarships",
            "scholarship_cycles",
            "scholarship_sources",
            "scholarship_claims",
            "scholarship_fields",
            "scholarship_requirements",
            "scholarship_funding",
            "portal_policies",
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
            "audit_logs",
            "outbox",
            "official_sources",
            "discovery_runs",
            "discovery_candidates",
            "verification_reviews",
        "notification_preferences",
    }
    )
    engine.dispose()


def test_user_owned_tables_have_owner_columns() -> None:
    _load_models()
    for table_name in OWNER_TABLES:
        table = Base.metadata.tables[table_name]
        if table_name == "users":
            assert "id" in table.c
        else:
            assert "user_id" in table.c


def test_composite_ownership_foreign_keys_are_declared() -> None:
    _load_models()
    application_versions = Base.metadata.tables["application_versions"]
    application_approval = Base.metadata.tables["application_approvals"]
    document_version = Base.metadata.tables["document_versions"]

    application_fk = next(
        fk
        for fk in application_versions.foreign_key_constraints
        if fk.name == "fk_application_versions_application_id_user_id_applications"
    )
    assert tuple(application_fk.column_keys) == ("application_id", "user_id")
    assert tuple(element.target_fullname for element in application_fk.elements) == (
        "applications.id",
        "applications.user_id",
    )

    approval_fk = next(
        fk
        for fk in application_approval.foreign_key_constraints
        if fk.name == "fk_application_approvals_version_id_user_id_application_versions"
    )
    assert tuple(approval_fk.column_keys) == ("version_id", "user_id")

    document_fk = next(
        fk
        for fk in document_version.foreign_key_constraints
        if fk.name == "fk_document_versions_document_id_user_id_student_documents"
    )
    assert tuple(document_fk.column_keys) == ("document_id", "user_id")


def test_exact_money_and_partial_approval_index_are_modelled() -> None:
    _load_models()
    funding = Base.metadata.tables["scholarship_funding"]
    amount_type = funding.c.amount.type
    assert isinstance(amount_type, Numeric)
    assert amount_type.precision == 18
    assert amount_type.scale == 2
    assert funding.c.amount.nullable

    approvals = Base.metadata.tables["application_approvals"]
    live_index = next(
        index
        for index in approvals.indexes
        if index.name == "uq_application_approvals_live_version"
    )
    assert live_index.unique
    assert str(live_index.dialect_options["postgresql"]["where"]) == (
        "consumed_at IS NULL AND voided_at IS NULL"
    )


def test_numeric_money_type_uses_decimal() -> None:
    _load_models()
    amount_type = Base.metadata.tables["scholarship_funding"].c.amount.type
    assert amount_type.python_type is Decimal
