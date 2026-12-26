"""Base Celery task with bounded retry policy, dead-lettering, and logging."""

from __future__ import annotations

import logging
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NoReturn

from celery import Task
from pydantic import ValidationError

from scholar.core.logging import bind_request_id, reset_request_id
from workers.envelope import JobEnvelope, JobStatus, parse_envelope

logger = logging.getLogger(__name__)

DEFAULT_MAX_RETRIES = 3
RETRY_BASE_DELAY_SECONDS = 2.0
RETRY_MAX_DELAY_SECONDS = 60.0
RETRY_JITTER_FRACTION = 0.25


class PermanentTaskError(Exception):
    """A failure that must not be retried (policy, validation, authorization)."""


class TransientTaskError(Exception):
    """A bounded-retry failure such as a transient provider timeout."""


@dataclass(frozen=True)
class FailurePlan:
    """Decision for one failed task attempt."""

    retry: bool
    reason: str
    countdown: float | None = None


def is_submit_task(task_name: str) -> bool:
    """Submit-class tasks are never retried, even on transient-looking errors.

    Any task-name segment that is ``submit`` or starts/ends with ``submit_`` /
    ``_submit`` is treated as submit-class, e.g. ``workers.tasks.applications.submit``
    and ``workers.tasks.applications.submit_application``.
    """

    for part in task_name.split("."):
        normalized = part.lower()
        if (
            normalized == "submit"
            or normalized.startswith("submit_")
            or normalized.endswith("_submit")
        ):
            return True
    return False


def backoff_seconds(
    retry_number: int,
    *,
    base: float = RETRY_BASE_DELAY_SECONDS,
    cap: float = RETRY_MAX_DELAY_SECONDS,
    rng: Callable[[], float] = random.random,
) -> float:
    """Return exponential backoff with bounded jitter for 1-based retry numbers."""

    exponential = min(cap, base * (2 ** max(0, retry_number - 1)))
    jitter = exponential * RETRY_JITTER_FRACTION * rng()
    return round(min(cap, exponential + jitter), 3)


def plan_failure(
    task_name: str,
    exc: BaseException,
    *,
    retry_count: int,
    max_retries: int = DEFAULT_MAX_RETRIES,
    rng: Callable[[], float] = random.random,
) -> FailurePlan:
    """Decide retry vs dead-letter for a failed attempt.

    Only :class:`TransientTaskError` is retryable. Submit-class tasks and
    permanent/validation/non-transient failures dead-letter immediately.
    """

    if is_submit_task(task_name):
        return FailurePlan(retry=False, reason="submit_never_retried")
    if isinstance(exc, (PermanentTaskError, ValidationError)):
        return FailurePlan(retry=False, reason="permanent_error")
    if not isinstance(exc, TransientTaskError):
        return FailurePlan(retry=False, reason="non_transient_error")
    if retry_count >= max_retries:
        return FailurePlan(retry=False, reason="retry_exhausted")
    return FailurePlan(
        retry=True,
        reason="transient_error",
        countdown=backoff_seconds(retry_count + 1, rng=rng),
    )


class ScholarTask(Task[..., Any]):
    """Base task enforcing ack-late delivery, bounded retries, and safe logs."""

    abstract = True
    acks_late = True
    reject_on_worker_lost = True
    max_retries = DEFAULT_MAX_RETRIES
    ignore_result = False

    def _log_fields(self, envelope: JobEnvelope | None) -> dict[str, object]:
        fields: dict[str, object] = {"task": self.name}
        if envelope is not None:
            fields.update(
                {
                    "workflow_id": envelope.workflow_id,
                    "task_id": envelope.task_id,
                    "idempotency_key": envelope.idempotency_key,
                }
            )
        return fields

    def record_dead_letter(
        self,
        reason: str,
        exc: BaseException,
        *,
        envelope: JobEnvelope | None = None,
        retry_count: int = 0,
    ) -> None:
        """Emit a redacted structured dead-letter event for failed jobs."""

        fields = self._log_fields(envelope)
        fields.update(
            {
                "status": JobStatus.DEAD_LETTERED.value,
                "reason": reason,
                "error_class": type(exc).__name__,
                "retry_count": retry_count,
                "dead_letter": True,
            }
        )
        logger.error("task.dead_lettered", extra=fields)

    def _retry_or_fail(self, exc: Exception, envelope: JobEnvelope) -> NoReturn:
        retry_count = int(self.request.retries or 0)
        plan = plan_failure(self.name, exc, retry_count=retry_count)
        if plan.retry:
            logger.warning(
                "task.retry_scheduled",
                extra={
                    **self._log_fields(envelope),
                    "status": JobStatus.RETRY_SCHEDULED.value,
                    "attempt": retry_count + 1,
                    "reason": plan.reason,
                    "countdown": plan.countdown,
                    "error_class": type(exc).__name__,
                },
            )
            raise self.retry(
                exc=exc,
                countdown=plan.countdown,
                max_retries=self.max_retries,
            )
        self.record_dead_letter(
            plan.reason,
            exc,
            envelope=envelope,
            retry_count=retry_count,
        )
        raise exc

    def run_envelope(
        self,
        payload: object,
        handler: Callable[[JobEnvelope], dict[str, Any]],
    ) -> dict[str, Any]:
        """Validate a job envelope, run a handler, and apply failure policy."""

        try:
            if isinstance(payload, (str, bytes, bytearray, dict)):
                envelope = parse_envelope(payload)
            else:
                raise ValueError("job envelope must be a mapping or JSON object")
        except (ValidationError, ValueError) as exc:
            self.record_dead_letter("invalid_envelope", exc)
            raise PermanentTaskError("invalid job envelope") from exc

        token = bind_request_id(envelope.task_id)
        try:
            retry_count = int(self.request.retries or 0)
            logger.info(
                "task.started",
                extra={
                    **self._log_fields(envelope),
                    "status": JobStatus.RUNNING.value,
                    "attempt": retry_count + 1,
                },
            )
            try:
                result = handler(envelope)
            except Exception as exc:  # policy decides retry vs dead-letter
                self._retry_or_fail(exc, envelope)
            logger.info(
                "task.succeeded",
                extra={
                    **self._log_fields(envelope),
                    "status": JobStatus.SUCCEEDED.value,
                    "attempt": retry_count + 1,
                },
            )
            return result
        finally:
            reset_request_id(token)
