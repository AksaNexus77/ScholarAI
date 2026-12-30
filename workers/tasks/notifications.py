"""Scheduled notification tasks (Model 20).

A periodic job scans upcoming deadlines and creates deduplicated reminders for
students tracking those cycles, respecting preferences. The job is idempotent
per (user, cycle, deadline, window) so repeated runs do not duplicate
notifications.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from celery import shared_task
from sqlalchemy import select

from scholar.core.db import get_session_factory
from scholar.modules.applications.infrastructure.models import Application
from scholar.modules.assessment.infrastructure.models import EligibilityAssessment
from scholar.modules.notifications.application.service import NotificationService
from scholar.modules.scholarships.infrastructure.models import ScholarshipCycle
from workers.base import PermanentTaskError, ScholarTask
from workers.envelope import JobEnvelope, JobStatus

REMIND_TASK_NAME = "workers.tasks.notifications.deadline_reminders"
DEFAULT_WINDOW_DAYS = 14
MAX_WINDOW_DAYS = 90


def scheduled_deadline_reminder_envelope() -> dict[str, object]:
    """Return a valid default envelope for the scheduled deadline sweep."""
    return JobEnvelope(
        workflow_id="scheduled-deadline-reminders",
        task_id="scheduled-deadline-reminders",
        idempotency_key="scheduled-deadline-reminders",
        input={"window_days": DEFAULT_WINDOW_DAYS},
    ).model_dump()


def _window_days(raw: object) -> int:
    if isinstance(raw, int) and not isinstance(raw, bool):
        window_days = raw
    elif isinstance(raw, str):
        try:
            window_days = int(raw)
        except ValueError as exc:
            raise PermanentTaskError("window_days must be an integer") from exc
    else:
        raise PermanentTaskError("window_days must be an integer")
    if window_days < 1 or window_days > MAX_WINDOW_DAYS:
        raise PermanentTaskError("window_days out of range")
    return window_days


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _handle_deadline_reminders(envelope: JobEnvelope) -> dict[str, Any]:
    window_days = _window_days(envelope.input.get("window_days", DEFAULT_WINDOW_DAYS))
    now = datetime.now(UTC)
    until = now + timedelta(days=window_days)

    created = 0
    deduplicated = 0
    suppressed = 0
    with get_session_factory()() as session:
        service = NotificationService(session)
        cycles = list(
            session.scalars(
                select(ScholarshipCycle).where(
                    ScholarshipCycle.deadline_at > now,
                    ScholarshipCycle.deadline_at <= until,
                )
            )
        )
        for cycle in cycles:
            deadline = _aware(cycle.deadline_at)
            if not now < deadline <= until:
                continue
            days_remaining = max(0, (deadline - now).days)
            user_ids = set(
                session.scalars(
                    select(EligibilityAssessment.user_id).where(
                        EligibilityAssessment.cycle_id == cycle.id,
                        EligibilityAssessment.result != "ineligible",
                    )
                )
            )
            user_ids.update(
                session.scalars(select(Application.user_id).where(Application.cycle_id == cycle.id))
            )
            for user_id in sorted(user_ids):
                dedupe_key = (
                    f"deadline_reminder:{user_id}:{cycle.id}:{window_days}:"
                    f"{deadline.date().isoformat()}"
                )
                notification, was_created = service.create_or_get(
                    user_id=user_id,
                    kind="deadline_upcoming",
                    ref={
                        "cycle_id": str(cycle.id),
                        "scholarship_id": str(cycle.scholarship_id),
                        "deadline_at": deadline.isoformat(),
                        "days_remaining": days_remaining,
                        "window_days": window_days,
                    },
                    dedupe_key=dedupe_key,
                )
                if notification is None:
                    suppressed += 1
                elif was_created:
                    created += 1
                else:
                    deduplicated += 1
        session.commit()

    return {
        "status": JobStatus.SUCCEEDED.value,
        "task_id": envelope.task_id,
        "created": created,
        "deduplicated": deduplicated,
        "suppressed": suppressed,
    }


@shared_task(bind=True, base=ScholarTask, name=REMIND_TASK_NAME)
def deadline_reminders(
    self: ScholarTask, payload: dict[str, object] | None = None
) -> dict[str, Any]:
    """Create idempotent upcoming-deadline reminders for opted-in students."""
    envelope_payload = payload if payload is not None else scheduled_deadline_reminder_envelope()
    return self.run_envelope(envelope_payload, _handle_deadline_reminders)
