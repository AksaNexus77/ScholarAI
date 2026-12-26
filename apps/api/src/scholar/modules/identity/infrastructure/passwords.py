"""Argon2id password hashing adapter."""

from __future__ import annotations

from typing import Protocol

from argon2 import PasswordHasher as Argon2PasswordHasherImpl
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


class PasswordHasher(Protocol):
    """Password hashing operations required by authentication."""

    def hash(self, password: str) -> str:
        """Return a password hash."""

    def verify(self, password: str, password_hash: str | None) -> bool:
        """Verify a password."""

    def needs_rehash(self, password_hash: str) -> bool:
        """Return whether the hash needs rehashing."""


class Argon2PasswordHasher:
    """Hash and verify passwords with Argon2id."""

    def __init__(self) -> None:
        self._hasher = Argon2PasswordHasherImpl()
        self._dummy_hash = self._hasher.hash("not-a-real-password")

    def hash(self, password: str) -> str:
        """Return a salted Argon2id hash."""
        return self._hasher.hash(password)

    def verify(self, password: str, password_hash: str | None) -> bool:
        """Verify a password, using a dummy hash for unknown accounts."""
        candidate = password_hash or self._dummy_hash
        try:
            return self._hasher.verify(candidate, password)
        except (InvalidHashError, VerificationError, VerifyMismatchError):
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        """Return whether the configured Argon2 parameters changed."""
        return self._hasher.check_needs_rehash(password_hash)
