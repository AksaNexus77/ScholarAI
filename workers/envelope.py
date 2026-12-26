"""Versioned job envelope and lifecycle status conventions for worker tasks."""

from __future__ import annotations

import json
from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ENVELOPE_SCHEMA_VERSION: Literal[1] = 1


class JobStatus(StrEnum):
    """Canonical task lifecycle statuses emitted in results and logs."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    RETRY_SCHEDULED = "retry_scheduled"
    FAILED = "failed"
    DEAD_LETTERED = "dead_lettered"


class JobEnvelope(BaseModel):
    """Strict job envelope every task must accept before calling services.

    ``idempotency_key`` is required so redelivered messages can be deduplicated
    by handlers; tasks are expected to be safe to run more than once.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    workflow_id: str = Field(min_length=1, max_length=128)
    task_id: str = Field(min_length=1, max_length=128)
    user_id: str | None = Field(default=None, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=256)
    input: dict[str, Any] = Field(default_factory=dict)
    schema_version: Literal[1] = ENVELOPE_SCHEMA_VERSION


def parse_envelope(payload: Mapping[str, Any] | str | bytes | bytearray) -> JobEnvelope:
    """Validate a decoded mapping or JSON string/bytes into a job envelope.

    Raises:
        ValueError: The payload is not valid JSON or violates the schema.
    """

    if isinstance(payload, (str, bytes, bytearray)):
        try:
            decoded: object = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError("job envelope is not valid JSON") from exc
        if not isinstance(decoded, Mapping):
            raise ValueError("job envelope must be a JSON object")
        payload = decoded
    return JobEnvelope.model_validate(payload)
