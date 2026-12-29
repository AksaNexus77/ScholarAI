"""Tests for typed configuration validation, safety gates, and masking."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from pydantic import SecretStr

from scholar.core.config import ConfigurationError, Settings, load_settings

OBJECT_STORAGE_ROOT = str(Path(tempfile.gettempdir()).resolve() / "scholarai-storage")

REQUIRED_FILE_ENV: dict[str, str] = {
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
    "SENTRY_ENVIRONMENT": "local",
}

PRODUCTION_ENV: dict[str, str] = {
    "SCHOLAR_ENV": "production",
    "SCHOLAR_LOG_LEVEL": "WARNING",
    "SCHOLAR_BASE_URL": "https://api.scholarai.example",
    "SCHOLAR_WEB_ORIGIN": "https://app.scholarai.example",
    "DATABASE_URL": "postgresql://scholar_migrator:prod-db-secret@db.scholarai.example:5432/scholarai",
    "DATABASE_APP_ROLE_URL": (
        "postgresql://scholar_app:prod-db-secret@db.scholarai.example:5432/scholarai"
    ),
    "REDIS_URL": "rediss://redis.scholarai.example:6379/0",
    "OBJECT_STORAGE_ENDPOINT": "https://storage.scholarai.example",
    "OBJECT_STORAGE_ROOT": OBJECT_STORAGE_ROOT,
    "OBJECT_STORAGE_MAX_BYTES": "20971520",
    "OTEL_EXPORTER_OTLP_ENDPOINT": "https://otel.scholarai.example",
    "SESSION_PEPPER": "prod-pepper-a1b2c3d4e5f6g7h8i9j0k1l2m3",
    "CSRF_SECRET": "prod-csrf-secret-a1b2c3d4e5f6g7h8i9j0",
    "SESSION_IDLE_TTL": "12h",
    "AUTH_ACCESS_TOKEN_TTL": "15m",
    "AUTH_REFRESH_TOKEN_TTL": "30d",
    "EMAIL_VERIFICATION_TTL": "24h",
    "PASSWORD_RESET_TTL": "30m",
    "EMAIL_FROM": "noreply@example.invalid",
    "SMTP_HOST": "smtp.scholarai.example",
    "SMTP_PORT": "587",
    "SMTP_USERNAME": "smtp-user",
    "SMTP_PASSWORD": "smtp-password",
    "SMTP_USE_TLS": "true",
    "SENTRY_ENVIRONMENT": "production",
}


def _apply_env(monkeypatch: pytest.MonkeyPatch, values: dict[str, str]) -> None:
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_local_settings_load_and_normalize(settings: Settings) -> None:
    assert settings.scholar_env == "local"
    assert settings.scholar_log_level == "INFO"
    assert settings.session_idle_ttl.total_seconds() == 12 * 3600
    assert settings.extension_token_ttl is None
    assert settings.llm_provider == "deterministic"
    assert settings.llm_model == ""
    assert settings.llm_base_url is None
    assert settings.llm_api_key is None
    assert settings.search_api_key is None
    assert settings.sentry_dsn is None
    assert settings.trusted_hosts == ("localhost",)
    assert settings.allowed_origins == ("http://localhost:3000",)
    assert settings.api_port == 8000
    assert settings.is_production is False


def test_secrets_are_masked_in_representations(settings: Settings) -> None:
    secrets = [
        "local-dev-only-not-a-secret",
        "local-dev-only-session-pepper-0123456789abcdef",
        "local-dev-only-csrf-secret-fedcba9876543210",
    ]
    rendered = repr(settings) + str(settings) + settings.model_dump_json()
    for secret in secrets:
        assert secret not in rendered
    assert "**********" in rendered
    assert settings.database_url.get_secret_value().endswith("@localhost:5432/scholarai")


def test_load_settings_reads_env_file(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for name in REQUIRED_FILE_ENV:
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(f"{name}={value}" for name, value in REQUIRED_FILE_ENV.items()) + "\n",
        encoding="utf-8",
    )
    settings = load_settings(env_file=env_file)
    assert settings.scholar_env == "local"
    assert settings.database_url.get_secret_value().startswith("postgresql://scholar_migrator:")


def test_missing_required_variable_fails_fast(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ConfigurationError) as exc_info:
        load_settings(env_file=None)
    message = str(exc_info.value)
    assert "DATABASE_URL" in message
    assert "local-dev-only-not-a-secret" not in message


def test_malformed_values_do_not_leak_secret_inputs(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:topsecretvalue@localhost:5432/")
    monkeypatch.setenv("SCHOLAR_LOG_LEVEL", "VERBOSE")
    with pytest.raises(ConfigurationError) as exc_info:
        load_settings(env_file=None)
    message = str(exc_info.value)
    assert "DATABASE_URL" in message
    assert "SCHOLAR_LOG_LEVEL" in message
    assert "topsecretvalue" not in message
    assert "local-dev-only" not in message


def test_database_roles_must_target_same_database(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(
        "DATABASE_APP_ROLE_URL",
        "postgresql://scholar_app:local-dev-only-not-a-secret@localhost:5432/other_db",
    )
    with pytest.raises(ConfigurationError, match="same database host and name"):
        load_settings(env_file=None)


def test_database_app_role_must_differ_from_migrator(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(
        "DATABASE_APP_ROLE_URL",
        "postgresql://scholar_migrator:another-password@localhost:5432/scholarai",
    )
    with pytest.raises(ConfigurationError, match="different role"):
        load_settings(env_file=None)


def test_production_settings_accept_secure_values(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _apply_env(monkeypatch, PRODUCTION_ENV)
    settings = load_settings(env_file=None)
    assert settings.is_production is True
    assert settings.trusted_hosts == ("api.scholarai.example",)
    assert settings.allowed_origins == ("https://app.scholarai.example",)


@pytest.mark.parametrize(
    ("name", "value", "expected"),
    [
        ("SCHOLAR_LOG_LEVEL", "DEBUG", "must not be DEBUG"),
        ("SCHOLAR_BASE_URL", "http://api.scholarai.example", "must use https"),
        ("SCHOLAR_WEB_ORIGIN", "http://app.scholarai.example", "must use https"),
        ("OBJECT_STORAGE_ENDPOINT", "http://storage.scholarai.example", "must use https"),
        ("REDIS_URL", "redis://redis.scholarai.example:6379/0", "must use rediss"),
        ("SCHOLAR_BASE_URL", "https://localhost:8000", "must not point to a local host"),
        ("SENTRY_ENVIRONMENT", "local", "must not be local"),
    ],
)
def test_insecure_production_values_are_rejected(
    base_env: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    value: str,
    expected: str,
) -> None:
    _apply_env(monkeypatch, PRODUCTION_ENV)
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigurationError, match=expected):
        load_settings(env_file=None)


def test_production_rejects_development_placeholder_secrets(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _apply_env(monkeypatch, PRODUCTION_ENV)
    monkeypatch.setenv("SESSION_PEPPER", "local-dev-only-replace-with-random-value")
    with pytest.raises(ConfigurationError, match="local-development placeholder"):
        load_settings(env_file=None)


def test_duration_format_is_validated(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SESSION_IDLE_TTL", "forever")
    with pytest.raises(ConfigurationError, match="SESSION_IDLE_TTL"):
        load_settings(env_file=None)


def test_optional_secret_whitespace_rejected(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_API_KEY", "key with spaces")
    with pytest.raises(ConfigurationError, match="LLM_API_KEY"):
        load_settings(env_file=None)


def test_optional_secret_values_can_be_loaded(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_API_KEY", "synthetic-llm-key")
    monkeypatch.setenv("SEARCH_API_KEY", "synthetic-search-key")
    settings = load_settings(env_file=None)
    assert isinstance(settings.llm_api_key, SecretStr)
    assert settings.llm_api_key.get_secret_value() == "synthetic-llm-key"
    assert "synthetic-llm-key" not in repr(settings)


def test_extra_environment_variables_are_ignored(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("UNRELATED_VARIABLE", "ignored-value")
    settings = load_settings(env_file=None)
    assert not hasattr(settings, "UNRELATED_VARIABLE")


def test_openai_compatible_provider_requires_model_base_url_and_key(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    with pytest.raises(ConfigurationError, match="LLM_MODEL"):
        load_settings(env_file=None)
    monkeypatch.setenv("LLM_MODEL", "example-model")
    with pytest.raises(ConfigurationError, match="LLM_BASE_URL"):
        load_settings(env_file=None)
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/v1")
    with pytest.raises(ConfigurationError, match="LLM_API_KEY"):
        load_settings(env_file=None)
    monkeypatch.setenv("LLM_API_KEY", "synthetic-llm-key")
    settings = load_settings(env_file=None)
    assert settings.llm_provider == "openai_compatible"
    assert settings.llm_model == "example-model"
    assert settings.llm_base_url == "https://llm.example/v1"
    assert settings.llm_api_key is not None
    assert "synthetic-llm-key" not in repr(settings)


def test_unknown_llm_provider_and_invalid_base_url_are_rejected(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "unknown-provider")
    with pytest.raises(ConfigurationError, match="LLM_PROVIDER"):
        load_settings(env_file=None)
    monkeypatch.setenv("LLM_PROVIDER", "deterministic")
    monkeypatch.setenv("LLM_BASE_URL", "https://user:secret@llm.example/v1")
    with pytest.raises(ConfigurationError, match="LLM_BASE_URL"):
        load_settings(env_file=None)


def test_production_rejects_insecure_llm_base_url(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _apply_env(monkeypatch, PRODUCTION_ENV)
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_MODEL", "example-model")
    monkeypatch.setenv("LLM_API_KEY", "synthetic-llm-key")
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.scholarai.example/v1")
    with pytest.raises(ConfigurationError, match="LLM_BASE_URL must use https"):
        load_settings(env_file=None)
    monkeypatch.setenv("LLM_BASE_URL", "https://localhost/v1")
    with pytest.raises(ConfigurationError, match="LLM_BASE_URL must not point to a local host"):
        load_settings(env_file=None)


def test_env_example_lists_all_documented_settings_variables() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    example_lines = (repo_root / ".env.example").read_text(encoding="utf-8").splitlines()
    documented = {
        line.split("=", 1)[0].strip()
        for line in example_lines
        if line.strip() and not line.lstrip().startswith("#") and "=" in line
    }
    assert {name.upper() for name in Settings.model_fields} <= documented
    for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL", "LLM_API_KEY"):
        assert name in documented
