"""Celery worker lifecycle hooks for graceful shutdown."""

from __future__ import annotations

import logging
from typing import Any

from celery.signals import worker_shutdown

from scholar.core.db import close_db

logger = logging.getLogger(__name__)

SHUTDOWN_HOOK_ID = "scholarai.worker_shutdown"


def on_worker_shutdown(sender: object | None = None, **kwargs: Any) -> None:
    """Log graceful shutdown and dispose pooled database connections."""

    logger.info("worker.shutdown", extra={"graceful": True})
    close_db()


def register_worker_signal_hooks() -> None:
    """Attach shutdown hooks once per process (idempotent via dispatch_uid)."""

    worker_shutdown.connect(
        on_worker_shutdown,
        weak=False,
        dispatch_uid=SHUTDOWN_HOOK_ID,
    )
