"""Redis-backed authentication rate limiting."""

from __future__ import annotations

from typing import Protocol

import redis

from scholar.core.config import Settings


class RateLimiter(Protocol):
    """A fixed-window rate limiter."""

    def allow(self, *, key: str, limit: int, window_seconds: int) -> bool:
        """Return whether a request is within the limit."""


class RedisRateLimiter:
    """Redis fixed-window limiter with fail-closed behavior."""

    def __init__(self, settings: Settings) -> None:
        self._client = redis.Redis.from_url(
            settings.redis_url.get_secret_value(),
            socket_connect_timeout=2,
            socket_timeout=2,
        )

    def allow(self, *, key: str, limit: int, window_seconds: int) -> bool:
        """Increment a Redis key and reject over-limit requests."""
        count = int(self._client.incr(key))
        if count == 1:
            self._client.expire(key, window_seconds)
        return count <= limit
