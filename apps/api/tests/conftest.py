"""Shared pytest fixtures: isolated environment, settings, and clean DB state."""

from __future__ import annotations

import logging
import tempfile
from collections.abc import Generator
from pathlib import Path

import pytest

from scholar.core.config import Settings, load_settings
from scholar.core.db import close_db

OBJECT_STORAGE_ROOT = str(Path(tempfile.gettempdir()).resolve() / "scholarai-storage")

DOCUMENTED_ENV_VARS = (
    "SCHOLAR_ENV",
    "SCHOLAR_LOG_LEVEL",
    "SCHOLAR_BASE_URL",
    "SCHOLAR_WEB_ORIGIN",
    "DATABASE_URL",
    "DATABASE_APP_ROLE_URL",
    "REDIS_URL",
    "OBJECT_STORAGE_ENDPOINT",
    "OBJECT_STORAGE_ROOT",
    "OBJECT_STORAGE_MAX_BYTES",
    "SESSION_PEPPER",
    "CSRF_SECRET",
    "SESSION_IDLE_TTL",
    "AUTH_ACCESS_TOKEN_TTL",
    "AUTH_REFRESH_TOKEN_TTL",
    "EMAIL_VERIFICATION_TTL",
    "PASSWORD_RESET_TTL",
    "EMAIL_FROM",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "SMTP_USE_TLS",
    "EXTENSION_TOKEN_TTL",
    "LLM_PROVIDER",
    "LLM_MODEL",
    "LLM_BASE_URL",
    "LLM_API_KEY",
    "SEARCH_API_KEY",
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "SENTRY_DSN",
    "SENTRY_ENVIRONMENT",
)

BASE_ENV: dict[str, str] = {
    "SCHOLAR_ENV": "local",
    "SCHOLAR_LOG_LEVEL": "INFO",
    "SCHOLAR_BASE_URL": "http://localhost:8000",
    "SCHOLAR_WEB_ORIGIN": "http://localhost:3000",
    "DATABASE_URL": (
        "postgresql://scholar_migrator:local-dev-only-not-a-secret@localhost:5432/scholarai"
    ),
    "DATABASE_APP_ROLE_URL": (
        "postgresql://scholar_app:local-dev-only-not-a-secret@localhost:5432/scholarai"
    ),
    "REDIS_URL": "redis://localhost:6379/0",
    "OBJECT_STORAGE_ENDPOINT": "http://localhost:9000",
    "OBJECT_STORAGE_ROOT": OBJECT_STORAGE_ROOT,
    "OBJECT_STORAGE_MAX_BYTES": "20971520",
    "SESSION_PEPPER": "local-dev-only-session-pepper-0123456789abcdef",
    "CSRF_SECRET": "local-dev-only-csrf-secret-fedcba9876543210",
    "SESSION_IDLE_TTL": "12h",
    "AUTH_ACCESS_TOKEN_TTL": "15m",
    "AUTH_REFRESH_TOKEN_TTL": "30d",
    "EMAIL_VERIFICATION_TTL": "24h",
    "PASSWORD_RESET_TTL": "30m",
    "EMAIL_FROM": "noreply@example.invalid",
    "SMTP_HOST": "localhost",
    "SMTP_PORT": "1025",
    "SMTP_USERNAME": "",
    "SMTP_PASSWORD": "",
    "SMTP_USE_TLS": "false",
    "EXTENSION_TOKEN_TTL": "",
    "LLM_PROVIDER": "deterministic",
    "LLM_MODEL": "",
    "LLM_BASE_URL": "",
    "LLM_API_KEY": "",
    "SEARCH_API_KEY": "",
    "OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4318",
    "SENTRY_DSN": "",
    "SENTRY_ENVIRONMENT": "local",
}


@pytest.fixture(autouse=True)
def _reset_process_state() -> Generator[None]:
    """Keep global DB/logging state isolated between tests."""
    root = logging.getLogger()
    original_level = root.level
    close_db()
    yield
    close_db()
    for handler in list(root.handlers):
        if getattr(handler, "_scholar_handler", False):
            root.removeHandler(handler)
            handler.close()
    root.setLevel(original_level)


@pytest.fixture
def base_env(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Remove ambient documented variables, then apply local test values."""
    for name in DOCUMENTED_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    for name, value in BASE_ENV.items():
        monkeypatch.setenv(name, value)
    return dict(BASE_ENV)


@pytest.fixture
def settings(base_env: dict[str, str]) -> Settings:
    """Validated local settings independent of any on-disk .env file."""
    return load_settings(env_file=None)
