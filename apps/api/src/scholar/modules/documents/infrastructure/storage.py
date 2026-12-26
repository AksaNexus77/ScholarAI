"""Local private document storage adapter."""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import datetime
from pathlib import Path
from typing import Protocol

from scholar.core.config import Settings


class DocumentStorage(Protocol):
    """Private document storage operations."""

    def store(
        self,
        *,
        user_id: uuid.UUID,
        storage_key: str,
        content: bytes,
    ) -> None:
        """Store private document bytes."""

    def read(self, *, storage_key: str) -> bytes:
        """Read private document bytes."""

    def delete(self, *, storage_key: str) -> None:
        """Delete private document bytes."""

    def download_token(
        self,
        *,
        storage_key: str,
        expires_at: datetime,
    ) -> str:
        """Create a signed download token."""

    def verify_download_token(
        self,
        *,
        storage_key: str,
        expires_at: datetime,
        token: str,
    ) -> bool:
        """Verify a signed download token."""


class LocalDocumentStorage:
    """Store private documents under an absolute local root."""

    def __init__(self, settings: Settings) -> None:
        self._root = settings.object_storage_root
        self._secret = settings.session_pepper.get_secret_value()
        self._root.mkdir(parents=True, exist_ok=True)

    def store(
        self,
        *,
        user_id: uuid.UUID,
        storage_key: str,
        content: bytes,
    ) -> None:
        """Store bytes under a user-prefixed safe path."""
        path = self._path(user_id=user_id, storage_key=storage_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(content)
        temporary.replace(path)

    def read(self, *, storage_key: str) -> bytes:
        """Read bytes from a safe storage key."""
        path = self._path(storage_key=storage_key)
        return path.read_bytes()

    def delete(self, *, storage_key: str) -> None:
        """Delete bytes from a safe storage key."""
        path = self._path(storage_key=storage_key)
        path.unlink(missing_ok=True)

    def download_token(
        self,
        *,
        storage_key: str,
        expires_at: datetime,
    ) -> str:
        """Create an HMAC download token."""
        return hmac.new(
            self._secret.encode("utf-8"),
            f"{storage_key}:{expires_at.isoformat()}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def verify_download_token(
        self,
        *,
        storage_key: str,
        expires_at: datetime,
        token: str,
    ) -> bool:
        """Verify an HMAC download token."""
        return hmac.compare_digest(
            token,
            self.download_token(
                storage_key=storage_key,
                expires_at=expires_at,
            ),
        )

    def _path(
        self,
        *,
        storage_key: str,
        user_id: uuid.UUID | None = None,
    ) -> Path:
        parts = storage_key.split("/")
        if (
            len(parts) != 2
            or parts[0] != str(user_id)
            and user_id is not None
            or parts[0] == ""
            or parts[1] == ""
        ):
            raise ValueError("invalid storage key")
        path = self._root.joinpath(*parts)
        if not path.resolve().is_relative_to(self._root.resolve()):
            raise ValueError("storage key escapes storage root")
        return path
