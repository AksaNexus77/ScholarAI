"""Celery Beat schedule for periodic ScholarAI jobs.

The scheduler process must run as a single replica. Deadline reminders run
every morning and are idempotent per (user, window).
"""

from __future__ import annotations

from typing import Final

from workers.tasks.notifications import (
    REMIND_TASK_NAME,
    scheduled_deadline_reminder_envelope,
)
from workers.tasks.research import (
    DISCOVERY_TASK_NAME,
    scheduled_discovery_envelope,
)

BEAT_SCHEDULE: Final[dict[str, dict[str, object]]] = {
    "deadline-reminders": {
        "task": REMIND_TASK_NAME,
        "schedule": 86400,  # daily, seconds
        "args": [scheduled_deadline_reminder_envelope()],
        "options": {"queue": "notifications"},
    },
    "discovery-refresh": {
        "task": DISCOVERY_TASK_NAME,
        "schedule": 86400,  # daily queued-run sweep, seconds
        "args": [scheduled_discovery_envelope()],
        "options": {"queue": "research"},
    },
}
beat_schedule = BEAT_SCHEDULE
