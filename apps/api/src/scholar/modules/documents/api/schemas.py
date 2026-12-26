"""Document request and response schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel


class DocumentResponse(BaseModel):
    """Document metadata and derived status."""

    id: uuid.UUID
    user_id: uuid.UUID
    category: str
    current_version_id: uuid.UUID | None
    status: str
    file_name: str | None
    mime: str | None
    size: int | None
    sha256: str | None
    expires_on: date | None
    scan_state: str | None


class DocumentListResponse(BaseModel):
    """Current student's documents."""

    items: list[DocumentResponse]


class DownloadURLResponse(BaseModel):
    """Signed private download URL."""

    url: str
    expires_at: datetime
