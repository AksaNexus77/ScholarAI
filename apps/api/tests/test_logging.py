"""Tests for structured JSON logging, correlation IDs, and redaction."""

from __future__ import annotations

import io
import json
import logging
import sys

import pytest

from scholar.core.config import Settings
from scholar.core.logging import (
    REDACTED,
    JsonFormatter,
    bind_request_id,
    configure_logging,
    current_request_id,
    redact_text,
    redact_value,
    reset_request_id,
)


def test_request_id_binding_and_reset() -> None:
    assert current_request_id() is None
    token = bind_request_id("req-123")
    try:
        assert current_request_id() == "req-123"
    finally:
        reset_request_id(token)
    assert current_request_id() is None


def test_json_formatter_emits_required_fields_and_correlation() -> None:
    formatter = JsonFormatter(service="api")
    record = logging.LogRecord(
        name="scholarai.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="request.completed",
        args=(),
        exc_info=None,
    )
    record.__dict__["method"] = "GET"
    token = bind_request_id("correlation-abc")
    try:
        payload = json.loads(formatter.format(record))
    finally:
        reset_request_id(token)

    assert payload["timestamp"].endswith("Z")
    assert payload["level"] == "INFO"
    assert payload["service"] == "api"
    assert payload["logger"] == "scholarai.test"
    assert payload["event"] == "request.completed"
    assert payload["request_id"] == "correlation-abc"
    assert payload["method"] == "GET"


def test_json_formatter_redacts_secrets_in_fields_messages_and_tracebacks() -> None:
    formatter = JsonFormatter(service="worker")
    try:
        raise ValueError("password=hunter2 postgresql://user:dbpass@db:5432/app")
    except ValueError:
        record = logging.LogRecord(
            name="scholarai.test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="connect failed for postgresql://user:dbpass@db:5432/app Bearer abc.def.ghi",
            args=(),
            exc_info=sys.exc_info(),
        )

    record.__dict__["authorization"] = "Bearer topsecret"
    record.__dict__["api_key"] = "sk-live-secret"
    record.__dict__["tokens"] = 42
    record.__dict__["payload"] = b"raw-bytes"
    record.__dict__["nested"] = {
        "csrf_secret": "hidden-csrf",
        "items": ["Bearer nested-token", "safe"],
    }

    line = formatter.format(record)
    payload = json.loads(line)
    for leaked in (
        "hunter2",
        "dbpass",
        "abc.def.ghi",
        "topsecret",
        "sk-live-secret",
        "hidden-csrf",
        "nested-token",
        "raw-bytes",
    ):
        assert leaked not in line

    assert payload["authorization"] == REDACTED
    assert payload["api_key"] == REDACTED
    assert payload["tokens"] == 42
    assert payload["payload"] == "[9 bytes]"
    assert payload["nested"]["csrf_secret"] == REDACTED
    assert payload["nested"]["items"][1] == "safe"
    assert REDACTED in payload["event"]
    assert REDACTED in payload["exception"]


def test_redact_helpers_handle_credentials_and_nested_structures() -> None:
    text = redact_text(
        "Authorization: Bearer one.two password=three token: four http://user:five@example.test"
    )
    for secret in ("one.two", "three", "four", "five"):
        assert secret not in text
    value = redact_value({"secret_key": "x", "items": [{"prompt": "private"}, 3]})
    assert value == {"secret_key": REDACTED, "items": [{"prompt": REDACTED}, 3]}


def test_configure_logging_writes_json_with_service_role(
    settings: Settings,
) -> None:
    stream = io.StringIO()
    configure_logging(settings, role="worker", stream=stream)
    logger = logging.getLogger("scholarai.logging-test")
    token = bind_request_id("req-log-1")
    try:
        logger.info("worker.started", extra={"user_id": "user-1"})
    finally:
        reset_request_id(token)

    payload = json.loads(stream.getvalue().strip().splitlines()[-1])
    assert payload["service"] == "worker"
    assert payload["event"] == "worker.started"
    assert payload["request_id"] == "req-log-1"
    assert payload["user_id"] == "user-1"
    assert payload["timestamp"].endswith("Z")


def test_configure_logging_rejects_unknown_role(settings: Settings) -> None:
    with pytest.raises(ValueError, match="role must be one of"):
        configure_logging(settings, role="unknown")
