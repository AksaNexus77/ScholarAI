"""Readiness probes for external dependencies."""

from __future__ import annotations

import logging

import redis

from scholar.core.config import Settings
from scholar.core.db import ping_database

logger = logging.getLogger(__name__)


def ping_redis(settings: Settings) -> bool:
    """Return whether Redis answers PING; never raises or logs credentials."""
    client: redis.Redis | None = None
    try:
        client = redis.Redis.from_url(
            settings.redis_url.get_secret_value(),
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        return bool(client.ping())
    except Exception:
        logger.warning("readiness.redis_unavailable")
        return False
    finally:
        if client is not None:
            client.close()


def check_readiness(settings: Settings) -> dict[str, str]:
    """Return dependency status labels without exposing connection details."""
    return {
        "database": "ok" if ping_database(settings) else "unavailable",
        "redis": "ok" if ping_redis(settings) else "unavailable",
    }
