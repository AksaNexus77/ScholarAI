"""Celery Beat schedule for periodic ScholarAI jobs.

The scheduler process must run as a single replica. Deadline reminders run
every morning and are idempotent per (user, window).
"""

from __future__ import annotations

from typing import Final

from workers.tasks.notifications import REMIND_TASK_NAME

BEAT_SCHEDULE: Final[dict[str, dict[str, object]]] = {
    "deadline-reminders": {
        "task": REMIND_TASK_NAME,
        "schedule": 86400,  # daily, seconds
        "args": [{"window_days": 14}],
        "options": {"queue": "notifications"},
    }
}
beat_schedule = BEAT_SCHEDULE
