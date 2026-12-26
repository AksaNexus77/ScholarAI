"""Append-only audit and transactional outbox persistence."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from scholar.core.db import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, json_type


class AuditLog(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only, non-personal audit event."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint(
            "actor_type IN ('student', 'admin', 'system', 'extension')",
            name="actor_type_valid",
        ),
        Index("ix_audit_logs_actor_created", "actor_id", "created_at"),
        Index("ix_audit_logs_entity", "entity_type", "entity_id"),
        Index("ix_audit_logs_created", "created_at"),
    )

    actor_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    actor_type: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    metadata_: Mapped[dict[str, object]] = mapped_column(
        "metadata", json_type(), nullable=False, server_default=text("'{}'")
    )


class Outbox(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Transactional event outbox."""

    __tablename__ = "outbox"
    __table_args__ = (
        Index(
            "ix_outbox_unpublished",
            "published_at",
            postgresql_where=text("published_at IS NULL"),
        ),
    )

    event: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
