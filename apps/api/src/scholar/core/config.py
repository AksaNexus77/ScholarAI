"""Typed, fail-fast runtime configuration for API and worker processes.

Only the environment variables documented in the root ``.env.example`` are
read. Secret values use :class:`pydantic.SecretStr` so representations and
logs mask them. Configuration errors never echo environment values.
"""

from __future__ import annotations

import re
from datetime import timedelta
from enum import StrEnum
from pathlib import Path
from typing import Literal
from urllib.parse import SplitResult, urlsplit

from pydantic import SecretStr, ValidationError, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_SECRET_LENGTH = 32
_SESSION_IDLE_MIN_SECONDS = 5 * 60
_SESSION_IDLE_MAX_SECONDS = 24 * 60 * 60
_EXTENSION_TTL_MAX_SECONDS = 365 * 24 * 60 * 60
_DURATION_PATTERN = re.compile(r"^(?P<amount>\d+)(?P<unit>[smhd])$")
_DURATION_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
_LOCAL_HOSTNAMES = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0"})  # noqa: S104 - denylist literal
_DEV_PLACEHOLDER_MARKERS = ("local-dev-only", "replace-with-random-value")
_SENTRY_ENV_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


class Environment(StrEnum):
    """Supported deployment environments (exact `SCHOLAR_ENV` spellings)."""

    LOCAL = "local"
    CI = "ci"
    STAGING = "staging"
    PRODUCTION = "production"


class ConfigurationError(RuntimeError):
    """Raised when runtime configuration is missing or invalid (secret-free)."""


def _parse_duration_seconds(name: str, value: object, *, required: bool) -> timedelta | None:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        if required:
            raise ValueError(
                f"{name} is required and must be a duration like 12h, 30m, 45s, or 1d."
            )
        return None
    if isinstance(value, timedelta):
        seconds = int(value.total_seconds())
    elif isinstance(value, str):
        match = _DURATION_PATTERN.fullmatch(value.strip())
        if match is None:
            raise ValueError(f"{name} must be a duration like 12h, 30m, 45s, or 1d.")
        seconds = int(match.group("amount")) * _DURATION_UNITS[match.group("unit")]
    else:
        raise ValueError(f"{name} must be a duration like 12h, 30m, 45s, or 1d.")
    if seconds <= 0:
        raise ValueError(f"{name} must be greater than zero.")
    return timedelta(seconds=seconds)


def _parse_http_url(
    name: str,
    raw: str,
    *,
    origin_only: bool = False,
    allow_userinfo: bool = False,
) -> str:
    value = raw.strip()
    if not value:
        raise ValueError(f"{name} must not be empty.")
    if any(character.isspace() for character in value):
        raise ValueError(f"{name} must not contain whitespace.")
    try:
        parts = urlsplit(value)
        _ = parts.port
    except ValueError:
        raise ValueError(f"{name} must be a valid http(s) URL.") from None
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError(f"{name} must be a valid http(s) URL.")
    if not allow_userinfo and (parts.username is not None or parts.password is not None):
        raise ValueError(f"{name} must not contain embedded credentials.")
    if parts.query or parts.fragment:
        raise ValueError(f"{name} must not contain a query string or fragment.")
    if origin_only and parts.path not in {"", "/"}:
        raise ValueError(f"{name} must be an origin without a path.")
    netloc = parts.netloc.lower()
    if origin_only:
        return f"{parts.scheme}://{netloc}"
    return f"{parts.scheme}://{netloc}{parts.path.rstrip('/')}"


def _parse_postgres_url(name: str, raw: str) -> str:
    value = raw.strip()
    if not value:
        raise ValueError(f"{name} must not be empty.")
    if any(character.isspace() for character in value):
        raise ValueError(f"{name} must not contain whitespace.")
    try:
        parts = urlsplit(value)
        _ = parts.port
    except ValueError:
        raise ValueError(f"{name} must be a valid PostgreSQL URL.") from None
    if parts.scheme not in {"postgresql", "postgresql+psycopg"}:
        raise ValueError(f"{name} must use a postgresql:// or postgresql+psycopg:// URL.")
    if not parts.username:
        raise ValueError(f"{name} must include a username.")
    if not parts.password:
        raise ValueError(f"{name} must include a password.")
    if not parts.hostname:
        raise ValueError(f"{name} must include a host.")
    if not parts.path or parts.path == "/":
        raise ValueError(f"{name} must include a database name.")
    if parts.fragment:
        raise ValueError(f"{name} must not contain a fragment.")
    return value


def _parse_redis_url(name: str, raw: str) -> str:
    value = raw.strip()
    if not value:
        raise ValueError(f"{name} must not be empty.")
    if any(character.isspace() for character in value):
        raise ValueError(f"{name} must not contain whitespace.")
    try:
        parts = urlsplit(value)
        _ = parts.port
    except ValueError:
        raise ValueError(f"{name} must be a valid Redis URL.") from None
    if parts.scheme not in {"redis", "rediss"} or not parts.hostname:
        raise ValueError(f"{name} must be a redis:// or rediss:// URL with a host.")
    if parts.fragment:
        raise ValueError(f"{name} must not contain a fragment.")
    return value


def _parts_for(name: str, value: str) -> SplitResult:
    parts = urlsplit(value)
    if not parts.hostname:
        raise ValueError(f"{name} must include a host.")
    return parts


def _is_local_host(hostname: str | None) -> bool:
    if hostname is None:
        return True
    host = hostname.lower().rstrip(".")
    return host in _LOCAL_HOSTNAMES or host.endswith(".local")


def _effective_port(parts: SplitResult, default: int) -> int:
    return parts.port if parts.port is not None else default


class Settings(BaseSettings):
    """Validated runtime settings loaded from documented environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        populate_by_name=True,
        alias_generator=str.upper,
        extra="ignore",
        frozen=True,
    )

    scholar_env: Environment
    scholar_log_level: str
    scholar_base_url: str
    scholar_web_origin: str
    database_url: SecretStr
    database_app_role_url: SecretStr
    redis_url: SecretStr
    object_storage_endpoint: str
    object_storage_root: Path
    object_storage_max_bytes: int
    session_pepper: SecretStr
    csrf_secret: SecretStr
    session_idle_ttl: timedelta
    auth_access_token_ttl: timedelta
    auth_refresh_token_ttl: timedelta
    email_verification_ttl: timedelta
    password_reset_ttl: timedelta
    email_from: str
    smtp_host: str
    smtp_port: int
    smtp_username: SecretStr | None = None
    smtp_password: SecretStr | None = None
    smtp_use_tls: bool
    extension_token_ttl: timedelta | None = None
    llm_provider: Literal["deterministic", "openai_compatible"] = "deterministic"
    llm_model: str = ""
    llm_base_url: str | None = None
    llm_api_key: SecretStr | None = None
    search_api_key: SecretStr | None = None
    otel_exporter_otlp_endpoint: str | None = None
    sentry_dsn: SecretStr | None = None
    sentry_environment: str

    @field_validator("scholar_log_level", mode="before")
    @classmethod
    def _validate_log_level(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("SCHOLAR_LOG_LEVEL is required.")
        normalized = value.strip().upper()
        if normalized not in _LOG_LEVELS:
            raise ValueError(
                "SCHOLAR_LOG_LEVEL must be one of DEBUG, INFO, WARNING, ERROR, CRITICAL."
            )
        return normalized

    @field_validator("scholar_base_url", mode="after")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        return _parse_http_url("SCHOLAR_BASE_URL", value)

    @field_validator("scholar_web_origin", mode="after")
    @classmethod
    def _validate_web_origin(cls, value: str) -> str:
        return _parse_http_url("SCHOLAR_WEB_ORIGIN", value, origin_only=True)

    @field_validator("database_url", mode="after")
    @classmethod
    def _validate_database_url(cls, value: SecretStr) -> SecretStr:
        return SecretStr(_parse_postgres_url("DATABASE_URL", value.get_secret_value()))

    @field_validator("database_app_role_url", mode="after")
    @classmethod
    def _validate_database_app_url(cls, value: SecretStr) -> SecretStr:
        return SecretStr(_parse_postgres_url("DATABASE_APP_ROLE_URL", value.get_secret_value()))

    @field_validator("redis_url", mode="after")
    @classmethod
    def _validate_redis(cls, value: SecretStr) -> SecretStr:
        return SecretStr(_parse_redis_url("REDIS_URL", value.get_secret_value()))

    @field_validator("object_storage_endpoint", mode="after")
    @classmethod
    def _validate_object_storage_endpoint(cls, value: str) -> str:
        return _parse_http_url("OBJECT_STORAGE_ENDPOINT", value)

    @field_validator("object_storage_root", mode="after")
    @classmethod
    def _validate_object_storage_root(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("OBJECT_STORAGE_ROOT must be an absolute path.")
        return value

    @field_validator("object_storage_max_bytes", mode="after")
    @classmethod
    def _validate_object_storage_max_bytes(cls, value: int) -> int:
        if value < 1 or value > 20 * 1024 * 1024:
            raise ValueError("OBJECT_STORAGE_MAX_BYTES must be between 1 and 20 MB.")
        return value

    @field_validator("session_pepper", mode="after")
    @classmethod
    def _validate_session_pepper(cls, value: SecretStr) -> SecretStr:
        return _validate_required_secret("SESSION_PEPPER", value)

    @field_validator("csrf_secret", mode="after")
    @classmethod
    def _validate_csrf_secret(cls, value: SecretStr) -> SecretStr:
        return _validate_required_secret("CSRF_SECRET", value)

    @field_validator("session_idle_ttl", mode="before")
    @classmethod
    def _validate_session_idle_ttl(cls, value: object) -> object:
        parsed = _parse_duration_seconds("SESSION_IDLE_TTL", value, required=True)
        if parsed is None:
            raise ValueError("SESSION_IDLE_TTL is required.")
        seconds = int(parsed.total_seconds())
        if seconds < _SESSION_IDLE_MIN_SECONDS or seconds > _SESSION_IDLE_MAX_SECONDS:
            raise ValueError("SESSION_IDLE_TTL must be between 5m and 24h.")
        return parsed

    @field_validator(
        "auth_access_token_ttl",
        "auth_refresh_token_ttl",
        "email_verification_ttl",
        "password_reset_ttl",
        mode="before",
    )
    @classmethod
    def _validate_auth_duration(cls, value: object, info: ValidationInfo) -> object:
        name = str(info.field_name or "auth duration").upper()
        parsed = _parse_duration_seconds(name, value, required=True)
        if parsed is None:
            raise ValueError(f"{name} is required.")
        seconds = int(parsed.total_seconds())
        if name == "AUTH_ACCESS_TOKEN_TTL" and seconds > 15 * 60:
            raise ValueError("AUTH_ACCESS_TOKEN_TTL must not exceed 15m.")
        if name == "AUTH_REFRESH_TOKEN_TTL" and seconds > 30 * 86400:
            raise ValueError("AUTH_REFRESH_TOKEN_TTL must not exceed 30d.")
        return parsed

    @field_validator("email_from", mode="after")
    @classmethod
    def _validate_email_from(cls, value: str) -> str:
        normalized = value.strip()
        if normalized.count("@") != 1 or normalized.startswith("@") or normalized.endswith("@"):
            raise ValueError("EMAIL_FROM must be a valid sender address.")
        return normalized

    @field_validator("smtp_host", mode="after")
    @classmethod
    def _validate_smtp_host(cls, value: str) -> str:
        host = value.strip()
        if not host or any(character.isspace() for character in host):
            raise ValueError("SMTP_HOST must be a hostname without whitespace.")
        return host

    @field_validator("smtp_port", mode="after")
    @classmethod
    def _validate_smtp_port(cls, value: int) -> int:
        if value < 1 or value > 65535:
            raise ValueError("SMTP_PORT must be between 1 and 65535.")
        return value

    @field_validator("smtp_username", "smtp_password", mode="before")
    @classmethod
    def _empty_optional_smtp_secret_to_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("extension_token_ttl", mode="before")
    @classmethod
    def _validate_extension_token_ttl(cls, value: object) -> object:
        parsed = _parse_duration_seconds("EXTENSION_TOKEN_TTL", value, required=False)
        if parsed is None:
            return None
        if int(parsed.total_seconds()) > _EXTENSION_TTL_MAX_SECONDS:
            raise ValueError("EXTENSION_TOKEN_TTL must not exceed 365d.")
        return parsed

    @field_validator("llm_model", mode="after")
    @classmethod
    def _validate_llm_model(cls, value: str) -> str:
        model = value.strip()
        if model and (len(model) > 200 or any(character.isspace() for character in model)):
            raise ValueError("LLM_MODEL must not contain whitespace or exceed 200 characters.")
        return model

    @field_validator("llm_base_url", mode="before")
    @classmethod
    def _empty_llm_base_url_to_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("llm_base_url", mode="after")
    @classmethod
    def _validate_llm_base_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _parse_http_url("LLM_BASE_URL", value)

    @field_validator("llm_api_key", "search_api_key", mode="before")
    @classmethod
    def _empty_optional_secret_to_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("llm_api_key", "search_api_key", mode="after")
    @classmethod
    def _validate_optional_secret(
        cls, value: SecretStr | None, info: ValidationInfo
    ) -> SecretStr | None:
        if value is None:
            return None
        raw = value.get_secret_value()
        if not raw or raw.strip() != raw or any(character.isspace() for character in raw):
            name = str(info.field_name or "secret").upper()
            raise ValueError(f"{name} must be a non-empty value without whitespace.")
        return value

    @field_validator("otel_exporter_otlp_endpoint", mode="before")
    @classmethod
    def _empty_otel_to_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("otel_exporter_otlp_endpoint", mode="after")
    @classmethod
    def _validate_otel_endpoint(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _parse_http_url("OTEL_EXPORTER_OTLP_ENDPOINT", value)

    @field_validator("sentry_dsn", mode="before")
    @classmethod
    def _empty_sentry_dsn_to_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("sentry_dsn", mode="after")
    @classmethod
    def _validate_sentry_dsn(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        raw = value.get_secret_value().strip()
        if not raw or any(character.isspace() for character in raw):
            raise ValueError("SENTRY_DSN must be a valid http(s) URL.")
        try:
            parts = urlsplit(raw)
            _ = parts.port
        except ValueError:
            raise ValueError("SENTRY_DSN must be a valid http(s) URL.") from None
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.fragment:
            raise ValueError("SENTRY_DSN must be a valid http(s) URL.")
        return SecretStr(raw)

    @field_validator("sentry_environment", mode="before")
    @classmethod
    def _validate_sentry_environment(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("SENTRY_ENVIRONMENT is required.")
        normalized = value.strip().lower()
        if not _SENTRY_ENV_PATTERN.fullmatch(normalized):
            raise ValueError(
                "SENTRY_ENVIRONMENT must contain only lowercase letters, digits, "
                "hyphens, or underscores."
            )
        return normalized

    @model_validator(mode="after")
    def _validate_cross_field_safety(self) -> Settings:
        owner = _parts_for("DATABASE_URL", self.database_url.get_secret_value())
        app = _parts_for("DATABASE_APP_ROLE_URL", self.database_app_role_url.get_secret_value())
        if (
            owner.hostname != app.hostname
            or _effective_port(owner, 5432) != _effective_port(app, 5432)
            or owner.path != app.path
        ):
            raise ValueError(
                "DATABASE_URL and DATABASE_APP_ROLE_URL must target the same "
                "database host and name."
            )
        if owner.username == app.username:
            raise ValueError("DATABASE_APP_ROLE_URL must use a different role than DATABASE_URL.")

        if self.llm_provider == "openai_compatible":
            if not self.llm_model:
                raise ValueError("LLM_MODEL is required when LLM_PROVIDER is openai_compatible.")
            if self.llm_base_url is None:
                raise ValueError("LLM_BASE_URL is required when LLM_PROVIDER is openai_compatible.")
            if self.llm_api_key is None:
                raise ValueError("LLM_API_KEY is required when LLM_PROVIDER is openai_compatible.")

        if self.scholar_env in {Environment.STAGING, Environment.PRODUCTION}:
            for name, secret in (
                ("SESSION_PEPPER", self.session_pepper.get_secret_value()),
                ("CSRF_SECRET", self.csrf_secret.get_secret_value()),
            ):
                if any(marker in secret for marker in _DEV_PLACEHOLDER_MARKERS):
                    raise ValueError(f"{name} must not use a local-development placeholder.")
                if len(set(secret)) < 8:
                    raise ValueError(f"{name} must contain sufficient distinct characters.")

        if self.scholar_env == Environment.PRODUCTION:
            if self.scholar_log_level == "DEBUG":
                raise ValueError("SCHOLAR_LOG_LEVEL must not be DEBUG in production.")
            if not self.scholar_base_url.startswith("https://"):
                raise ValueError("SCHOLAR_BASE_URL must use https in production.")
            if not self.scholar_web_origin.startswith("https://"):
                raise ValueError("SCHOLAR_WEB_ORIGIN must use https in production.")
            if not self.object_storage_endpoint.startswith("https://"):
                raise ValueError("OBJECT_STORAGE_ENDPOINT must use https in production.")
            if not self.redis_url.get_secret_value().startswith("rediss://"):
                raise ValueError("REDIS_URL must use rediss:// in production.")
            public_urls = (
                ("SCHOLAR_BASE_URL", self.scholar_base_url),
                ("SCHOLAR_WEB_ORIGIN", self.scholar_web_origin),
                ("OBJECT_STORAGE_ENDPOINT", self.object_storage_endpoint),
                ("DATABASE_URL", self.database_url.get_secret_value()),
                ("DATABASE_APP_ROLE_URL", self.database_app_role_url.get_secret_value()),
                ("REDIS_URL", self.redis_url.get_secret_value()),
            )
            for name, value in public_urls:
                if _is_local_host(urlsplit(value).hostname):
                    raise ValueError(f"{name} must not point to a local host in production.")
            if self.otel_exporter_otlp_endpoint is not None and _is_local_host(
                urlsplit(self.otel_exporter_otlp_endpoint).hostname
            ):
                raise ValueError(
                    "OTEL_EXPORTER_OTLP_ENDPOINT must not point to a local host in production."
                )
            if self.llm_base_url is not None:
                if not self.llm_base_url.startswith("https://"):
                    raise ValueError("LLM_BASE_URL must use https in production.")
                if _is_local_host(urlsplit(self.llm_base_url).hostname):
                    raise ValueError("LLM_BASE_URL must not point to a local host in production.")
            if self.sentry_environment == "local":
                raise ValueError("SENTRY_ENVIRONMENT must not be local in production.")
            if _is_local_host(urlsplit(f"tcp://{self.smtp_host}").hostname):
                raise ValueError("SMTP_HOST must not point to a local host in production.")
            if not self.smtp_use_tls:
                raise ValueError("SMTP_USE_TLS must be true in production.")
        return self

    @property
    def trusted_hosts(self) -> tuple[str, ...]:
        """Hostnames accepted by the API host-validation middleware."""
        hostname = urlsplit(self.scholar_base_url).hostname
        return (hostname.lower(),) if hostname else ()

    @property
    def allowed_origins(self) -> tuple[str, ...]:
        """Origins allowed by CORS (the configured web dashboard origin only)."""
        return (self.scholar_web_origin,)

    @property
    def api_port(self) -> int:
        """Local listen port derived from `SCHOLAR_BASE_URL` (defaults to 8000 behind proxies)."""
        return urlsplit(self.scholar_base_url).port or 8000

    @property
    def is_production(self) -> bool:
        """Whether strict production safety gates are active."""
        return self.scholar_env == Environment.PRODUCTION


def _validate_required_secret(name: str, value: SecretStr) -> SecretStr:
    raw = value.get_secret_value()
    if len(raw) < MIN_SECRET_LENGTH:
        raise ValueError(f"{name} must be at least {MIN_SECRET_LENGTH} characters.")
    if raw.strip() != raw or not raw:
        raise ValueError(f"{name} must not have leading or trailing whitespace.")
    return value


def load_settings(env_file: str | Path | None = ".env") -> Settings:
    """Load and validate settings, translating failures into secret-free errors.

    Args:
        env_file: Dotenv path to read in addition to process environment variables;
            pass ``None`` to ignore dotenv files (used by isolated tests).
    """
    try:
        if env_file is None:
            return Settings(_env_file=None)
        return Settings(_env_file=env_file)
    except ValidationError as exc:
        problems: list[str] = []
        for error in exc.errors(include_url=False, include_context=False, include_input=False):
            location = ".".join(str(part) for part in error["loc"])
            problems.append(f"{location}: {error['msg']}")
        raise ConfigurationError("Invalid configuration: " + "; ".join(problems)) from None
