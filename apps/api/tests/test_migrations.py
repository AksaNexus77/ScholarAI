"""Tests for Alembic configuration, typed settings loading, and discovery."""

from __future__ import annotations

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


def test_alembic_config_points_to_migrations_and_no_revisions() -> None:
    config = Config(str(ALEMBIC_INI))
    script_location = config.get_main_option("script_location")
    assert script_location is not None
    assert Path(script_location) == MIGRATIONS_DIR
    script = ScriptDirectory.from_config(config)
    assert script.get_heads() == []
    assert list(script.walk_revisions()) == []
    assert Base.metadata.tables == {}


def test_alembic_env_loads_typed_settings_and_runs_offline(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    config = Config(str(ALEMBIC_INI))
    command.upgrade(config, "head", sql=True)
    assert Base.metadata.tables == {}
