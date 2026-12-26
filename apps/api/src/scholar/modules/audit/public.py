"""Public audit interface for cross-module event recording."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from scholar.modules.audit.infrastructure.models import AuditLog


def record_audit_event(
    session: Session,
    *,
    actor_id: uuid.UUID | None,
    actor_type: str,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    metadata: dict[str, Any],
) -> None:
    """Append a non-personal audit event in the caller's transaction."""
    session.add(
        AuditLog(
            actor_id=actor_id,
            actor_type=actor_type,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            metadata_=metadata,
        )
    )
