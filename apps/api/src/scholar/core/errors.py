"""Typed problem-details exceptions shared by application modules."""

from __future__ import annotations

from typing import Any


class ProblemException(Exception):
    """An application error that maps to an RFC 7807 problem response."""

    def __init__(
        self,
        status: int,
        code: str,
        detail: str,
        *,
        errors: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.errors = errors
        self.headers = headers
