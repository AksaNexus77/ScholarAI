"""Celery application entry point for ScholarAI workers and scheduler.

Start from the repository root::

    celery -A workers.celery_app worker
    celery -A workers.celery_app beat

Only the minimal system health task is registered in Model 01. Queue routing is
defined for all seven proposed queues so later models only add thin adapters.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

from celery import Celery
from kombu import Queue

from scholar.core.config import Settings, load_settings
from scholar.core.logging import configure_logging
from workers.schedules import BEAT_SCHEDULE
from workers.signals import register_worker_signal_hooks

CELERY_APP_NAME = "scholarai"

QUEUE_NAMES: tuple[str, ...] = (
    "research",
    "verification",
    "documents",
    "assessment",
    "ai",
    "notifications",
    "maintenance",
)

DEFAULT_QUEUE = "maintenance"

TASK_ROUTES: dict[str, dict[str, str]] = {
    "workers.tasks.research.*": {"queue": "research"},
    "workers.tasks.verification.*": {"queue": "verification"},
    "workers.tasks.documents.*": {"queue": "documents"},
    "workers.tasks.assessment.*": {"queue": "assessment"},
    "workers.tasks.ai.*": {"queue": "ai"},
    "workers.tasks.notifications.*": {"queue": "notifications"},
    "workers.tasks.maintenance.*": {"queue": "maintenance"},
    "workers.tasks.system.ping": {"queue": "maintenance"},
}

TASK_MODULES: tuple[str, ...] = (
    "workers.tasks.system",
    "workers.tasks.notifications",
    "workers.tasks.research",
)


def resolve_process_role(argv: Sequence[str] | None = None) -> str:
    """Return the logging role for the current Celery process."""

    args = list(sys.argv if argv is None else argv)
    return "scheduler" if "beat" in args else "worker"


def create_celery_app(
    settings: Settings | None = None,
    *,
    role: str | None = None,
    configure_logs: bool = True,
    env_file: str | Path | None = ".env",
) -> Celery:
    """Build a Celery app from validated settings, failing fast on bad config."""

    resolved = settings if settings is not None else load_settings(env_file=env_file)
    resolved_role = role if role is not None else resolve_process_role()
    if configure_logs:
        configure_logging(resolved, role=resolved_role)

    redis_url = resolved.redis_url.get_secret_value()
    app = Celery(
        CELERY_APP_NAME,
        broker=redis_url,
        backend=redis_url,
        include=list(TASK_MODULES),
    )
    app.conf.update(
        broker_connection_retry_on_startup=True,
        broker_transport_options={"visibility_timeout": 3600},
        timezone="UTC",
        enable_utc=True,
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        task_default_queue=DEFAULT_QUEUE,
        task_queues=tuple(Queue(name) for name in QUEUE_NAMES),
        task_routes=TASK_ROUTES,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        task_track_started=True,
        task_time_limit=600,
        task_soft_time_limit=540,
        task_ignore_result=False,
        worker_prefetch_multiplier=1,
        worker_cancel_long_running_tasks_on_connection_loss=True,
        worker_hijack_root_logger=False,
        beat_schedule=BEAT_SCHEDULE,
    )
    register_worker_signal_hooks()
    return app


celery_app = create_celery_app()
