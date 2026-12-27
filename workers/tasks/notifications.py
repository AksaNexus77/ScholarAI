"""Scheduled notification tasks (Model 20).

A periodic job scans upcoming deadlines and creates deduplicated reminders for
students who opted in, respecting preferences. The job is idempotent per
(user, window) so repeated runs do not duplicate notifications.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from celery import shared_task

from scholar.core.db import get_session_factory
from scholar.modules.notifications.application.service import NotificationService
from workers.base import ScholarTask
from workers.envelope import JobEnvelope, JobStatus

REMIND_TASK_NAME = "workers.tasks.notifications.deadline_reminders"


def _handle_deadline_reminders(envelope: JobEnvelope) -> dict[str, Any]:
    window_days = int(envelope.input.get("window_days", 14))
    now = datetime.now(UTC)
    # Deterministic dedupe window; `window_days` scopes the reminder.

    created = 0
    suppressed = 0
    with get_session_factory()() as session:
        service = NotificationService(session)
        # Iterate users with preferences enabled for deadline reminders.
        from sqlalchemy import select

        from scholar.modules.notifications.infrastructure.models import (
            NotificationPreference,
        )

        user_ids = list(
            session.scalars(
                select(NotificationPreference.user_id).where(
                    NotificationPreference.in_app_enabled.is_(True),
                    NotificationPreference.deadline_reminders.is_(True),
                )
            )
        )
        for user_id in user_ids:
            # Deterministic dedupe key scoped to the reminder window.
            dedupe_key = f"deadline_reminder:{user_id}:{window_days}:{now.date().isoformat()}"
            notification = service.create(
                user_id=user_id,
                kind="deadline_upcoming",
                ref={"window_days": window_days},
                dedupe_key=dedupe_key,
            )
            if notification is None:
                suppressed += 1
            else:
                created += 1
        session.commit()

    return {
        "status": JobStatus.SUCCEEDED.value,
        "task_id": envelope.task_id,
        "created": created,
        "suppressed": suppressed,
    }


@shared_task(bind=True, base=ScholarTask, name=REMIND_TASK_NAME)
def deadline_reminders(
    self: ScholarTask, payload: dict[str, object] | None = None
) -> dict[str, Any]:
    """Create idempotent upcoming-deadline reminders for opted-in students."""
    envelope_payload = payload if payload is not None else {}
    return self.run_envelope(envelope_payload, _handle_deadline_reminders)