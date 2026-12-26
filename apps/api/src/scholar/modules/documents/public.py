"""Public document interface for cross-module profile completion."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from scholar.modules.documents.infrastructure.repository import DocumentRepository


@dataclass(frozen=True)
class DocumentSummary:
    """Minimal document metadata exposed to other modules."""

    id: uuid.UUID
    category: str
    status: str
    expires_on: object | None


def list_document_summaries(
    session: Session,
    *,
    user_id: uuid.UUID,
) -> list[DocumentSummary]:
    """Return owner-scoped document summaries."""
    repository = DocumentRepository()
    return [
        DocumentSummary(
            id=document.id,
            category=document.category,
            status="available",
            expires_on=None,
        )
        for document in repository.list(session, user_id=user_id)
    ]
