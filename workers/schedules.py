"""Celery Beat schedule placeholder.

Model 01 defines no periodic business jobs. Later models add entries here;
the scheduler process must run as a single replica.
"""

from __future__ import annotations

from typing import Final

BEAT_SCHEDULE: Final[dict[str, dict[str, object]]] = {}
beat_schedule = BEAT_SCHEDULE
