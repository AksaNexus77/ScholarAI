"""Tests for Alembic configuration, typed settings loading, and discovery."""

from __future__ import annotations

import importlib
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from scholar.core.config import Settings
from scholar.core.db import Base

REPO_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "apps" / "api" / "alembic.ini"
MIGRATIONS_DIR = REPO_ROOT / "apps" / "api" / "migrations"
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


def _load_discovery_metadata() -> None:
    import importlib

    importlib.import_module("scholar.modules.scholarships.infrastructure.discovery_models")


def _load_model_metadata() -> None:
    for module_name in MODEL_MODULES:
        importlib.import_module(f"scholar.modules.{module_name}.infrastructure.models")
    _load_discovery_metadata()


def test_alembic_config_points_to_auth_revision() -> None:
    _load_model_metadata()
    config = Config(str(ALEMBIC_INI))
    script_location = config.get_main_option("script_location")
    assert script_location is not None
    assert Path(script_location) == MIGRATIONS_DIR
    script = ScriptDirectory.from_config(config)
    assert script.get_heads() == ["0015"]
    assert [revision.revision for revision in script.walk_revisions()] == [
        "0015",
        "0014",
        "0013",
        "0012",
        "0011",
        "0010",
        "0009",
        "0008",
        "0007",
        "0006",
        "0005",
        "0004",
        "0003",
        "0002",
        "0001",
    ]
    assert len(Base.metadata.tables) == 44


def test_alembic_env_loads_typed_settings_and_runs_offline(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    config = Config(str(ALEMBIC_INI))
    output = StringIO()
    with redirect_stdout(output):
        command.upgrade(config, "head", sql=True)
    sql = output.getvalue()
    assert "CREATE TABLE users" in sql
    assert "CREATE POLICY users_owner" in sql
    assert "CREATE TRIGGER application_versions_immutable" in sql
    assert "ck_application_approvals_expiry_within_24h" in sql
    assert "REVOKE UPDATE, DELETE ON TABLE audit_logs" in sql
    assert "CREATE OR REPLACE FUNCTION auth_register_user" in sql
    assert "CREATE UNIQUE INDEX ix_user_sessions_refresh_hash" in sql
    assert "ADD COLUMN privacy_settings" in sql
    assert "Computer Science" in sql
    assert "ADD COLUMN grading_system" in sql
    assert "ADD COLUMN responsibilities" in sql
    assert "ADD COLUMN overall_score" in sql
    assert "CREATE TABLE official_sources" in sql
    assert "CREATE TABLE discovery_runs" in sql
    assert "CREATE TABLE discovery_candidates" in sql
    assert "CREATE TABLE verification_reviews" in sql
    assert "ADD COLUMN content" in sql
    assert "ADD COLUMN missing_information" in sql
    assert "CREATE TABLE notification_preferences" in sql
    assert "CREATE TABLE discovery_ingestion_failures" in sql
    assert "ADD COLUMN provenance" in sql
    assert "ADD COLUMN last_verified_at" in sql
    assert "ADD COLUMN failure_count" in sql
    assert "ADD COLUMN untrusted_context" in sql
    assert "ADD COLUMN input" in sql
    assert "ADD COLUMN step_index" in sql
    assert "verification_changes" in sql
    assert len(Base.metadata.tables) == 44


def test_alembic_downgrade_generates_reversible_sql(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    config = Config(str(ALEMBIC_INI))
    output = StringIO()
    with redirect_stdout(output):
        command.downgrade(config, "0007:0006", sql=True)
    sql = output.getvalue()
    assert "DROP COLUMN overall_score" in sql
