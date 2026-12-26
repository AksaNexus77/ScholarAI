"""Minimal system task (health/smoke ping) registered for worker startup."""

from __future__ import annotations

from typing import Any

from celery import shared_task

from workers.base import ScholarTask
from workers.envelope import JobEnvelope, JobStatus

PING_TASK_NAME = "workers.tasks.system.ping"


def _default_ping_envelope() -> dict[str, object]:
    return {
        "workflow_id": "system",
        "task_id": "system-ping",
        "idempotency_key": "system-ping",
        "input": {},
        "schema_version": 1,
    }


def _handle_ping(envelope: JobEnvelope) -> dict[str, Any]:
    return {
        "status": JobStatus.SUCCEEDED.value,
        "task_id": envelope.task_id,
        "idempotency_key": envelope.idempotency_key,
        "ok": True,
    }


@shared_task(bind=True, base=ScholarTask, name=PING_TASK_NAME)
def ping(self: ScholarTask, payload: dict[str, object] | None = None) -> dict[str, Any]:
    """Validate an envelope and return an idempotent system health result."""

    envelope_payload = payload if payload is not None else _default_ping_envelope()
    return self.run_envelope(envelope_payload, _handle_ping)
