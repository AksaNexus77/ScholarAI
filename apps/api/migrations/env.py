"""Alembic environment for ScholarAI.

Reads the validated migration-role URL from :func:`scholar.core.config.load_settings`
so no credentials live in ``alembic.ini``. No business tables or revisions are
created by the foundation; later models register their metadata via ``Base``.
"""

from __future__ import annotations

import importlib
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scholar.core.config import load_settings
from scholar.core.db import Base, migration_database_url

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Import module-owned model metadata for Alembic discovery.
_MODEL_MODULES = (
    "admin",
    "ai",
    "applications",
    "assessment",
    "audit",
    "browser",
    "documents",
    "identity",
    "notifications",
    "profiles",
    "scholarships",
)
for _module_name in _MODEL_MODULES:
    importlib.import_module(f"scholar.modules.{_module_name}.infrastructure.models")

target_metadata = Base.metadata


def _database_url() -> str:
    return migration_database_url(load_settings())


def run_migrations_offline() -> None:
    """Run migrations without a live database connection."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against the configured migration-role database."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _database_url()
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
