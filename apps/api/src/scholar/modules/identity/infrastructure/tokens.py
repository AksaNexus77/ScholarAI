"""Opaque token generation and HMAC hashing helpers."""

from __future__ import annotations

import hashlib
import hmac
import secrets


def generate_token() -> str:
    """Generate an opaque 256-bit URL-safe token."""
    return secrets.token_urlsafe(32)


def hash_token(token: str, pepper: str) -> str:
    """HMAC-SHA256 hash a token with the server pepper."""
    return hmac.new(
        pepper.encode("utf-8"),
        token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def csrf_token(access_token: str, csrf_secret: str) -> str:
    """Derive a CSRF token from the access token and server secret."""
    return hmac.new(
        csrf_secret.encode("utf-8"),
        access_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def constant_time_equal(left: str, right: str) -> bool:
    """Compare two hashes without leaking content timing."""
    return hmac.compare_digest(left, right)
