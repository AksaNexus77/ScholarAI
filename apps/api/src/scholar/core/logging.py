"""Structured JSON logging with request correlation and secret redaction."""

from __future__ import annotations

import json
import logging
import re
import sys
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import TextIO

from scholar.core.config import Settings

REDACTED = "[REDACTED]"
LOG_ROLES = frozenset({"api", "worker", "scheduler"})

_request_id_var: ContextVar[str | None] = ContextVar("scholar_request_id", default=None)

_CREDENTIAL_URL_PATTERN = re.compile(r"(?P<scheme>[a-zA-Z][a-zA-Z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@")
_BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_KEY_VALUE_PATTERN = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|pepper|csrf|cookie|authorization)"
    r"(\s*[=:]\s*)([^\s,;&\"']+)"
)
_SENSITIVE_KEY_TOKENS = (
    "password",
    "passwd",
    "secret",
    "token",
    "authorization",
    "cookie",
    "api_key",
    "apikey",
    "pepper",
    "csrf",
    "dsn",
    "private_key",
    "credential",
    "document_text",
    "document_content",
    "ocr_text",
    "raw_text",
    "prompt",
)
_NON_SECRET_TOKEN_COUNT_KEYS = frozenset(
    {
        "tokens",
        "token_count",
        "tokens_used",
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
        "input_tokens",
        "output_tokens",
    }
)

_RESERVED_RECORD_FIELDS = frozenset(logging.makeLogRecord({}).__dict__) | {
    "message",
    "asctime",
    "exc_text",
    "stack_info",
}


def bind_request_id(request_id: str) -> Token[str | None]:
    """Bind a request/correlation ID to the current execution context."""
    return _request_id_var.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    """Restore the previous request/correlation ID binding."""
    _request_id_var.reset(token)


def current_request_id() -> str | None:
    """Return the active request/correlation ID, if any."""
    return _request_id_var.get()


def redact_text(text: str) -> str:
    """Mask credential URLs, bearer tokens, and inline secret assignments."""
    redacted = _CREDENTIAL_URL_PATTERN.sub(r"\g<scheme>[REDACTED]@", text)
    redacted = _BEARER_PATTERN.sub(f"Bearer {REDACTED}", redacted)
    return _KEY_VALUE_PATTERN.sub(rf"\1\2{REDACTED}", redacted)


def _is_sensitive_key(key: str) -> bool:
    normalized = key.lower()
    if normalized in _NON_SECRET_TOKEN_COUNT_KEYS or normalized.endswith("_tokens"):
        return False
    return any(token in normalized for token in _SENSITIVE_KEY_TOKENS)


def redact_value(value: object) -> object:
    """Recursively redact sensitive mappings/sequences and string credentials."""
    if isinstance(value, dict):
        return {
            str(key): (REDACTED if _is_sensitive_key(str(key)) else redact_value(item))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set, frozenset)):
        return [redact_value(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        # Never log raw document or payload bytes; keep only the size.
        return f"[{len(value)} bytes]"
    if hasattr(value, "get_secret_value"):
        return REDACTED
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return redact_text(str(value))


class JsonFormatter(logging.Formatter):
    """Format each log record as one UTF-8 JSON line with safe fields."""

    def __init__(self, *, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC)
            .isoformat()
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "service": self.service,
            "logger": record.name,
            "event": redact_text(record.getMessage()),
            "request_id": current_request_id(),
        }
        for key, value in record.__dict__.items():
            if key in _RESERVED_RECORD_FIELDS or key.startswith("_") or key in payload:
                continue
            payload[key] = REDACTED if _is_sensitive_key(key) else redact_value(value)
        if record.exc_info:
            exception_text = self.formatException(record.exc_info)
            payload["exception"] = redact_text(exception_text)
        elif record.exc_text:
            payload["exception"] = redact_text(record.exc_text)
        if record.stack_info:
            payload["stack"] = redact_text(self.formatStack(record.stack_info))
        return json.dumps(payload, ensure_ascii=False, default=str, separators=(",", ":"))


def configure_logging(
    settings: Settings,
    *,
    role: str,
    stream: TextIO | None = None,
) -> None:
    """Install the process JSON log handler for an API, worker, or scheduler role.

    Args:
        settings: Validated runtime settings supplying the log level.
        role: Process role reported in every log event.
        stream: Optional output stream (defaults to stdout; tests inject a buffer).
    """
    if role not in LOG_ROLES:
        raise ValueError("role must be one of api, worker, or scheduler.")
    root = logging.getLogger()
    for existing in list(root.handlers):
        if getattr(existing, "_scholar_handler", False):
            root.removeHandler(existing)
            existing.close()
    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.setFormatter(JsonFormatter(service=role))
    setattr(handler, "_scholar_handler", True)  # noqa: B010 - marks owned handler for idempotence
    root.addHandler(handler)
    root.setLevel(settings.scholar_log_level)


def log_exception(
    logger: logging.Logger,
    exc: BaseException,
    *,
    event: str = "unhandled_exception",
    **fields: object,
) -> None:
    """Log an exception with redacted structured fields and traceback."""
    logger.error(
        event,
        exc_info=(type(exc), exc, exc.__traceback__),
        extra={"error_class": type(exc).__name__, **fields},
    )
