"""Browser connection and command queue persistence."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from scholar.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin, json_type


class BrowserConnection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A paired browser extension instance."""

    __tablename__ = "browser_connections"
    __table_args__ = (
        UniqueConstraint("id", "user_id"),
        Index("ix_browser_connections_user_id", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    device: Mapped[dict[str, object] | None] = mapped_column(json_type(), nullable=True)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class BrowserCommand(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A resumable typed command for one application."""

    __tablename__ = "browser_commands"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('inspect', 'fill', 'select', 'attach', 'next', 'readback', 'submit')",
            name="kind_valid",
        ),
        CheckConstraint(
            "state IN ('pending', 'delivered', 'completed', 'failed', 'expired', 'cancelled')",
            name="state_valid",
        ),
        CheckConstraint("seq > 0", name="seq_positive"),
        UniqueConstraint("application_id", "seq"),
        ForeignKeyConstraint(
            ["connection_id", "user_id"],
            ["browser_connections.id", "browser_connections.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["application_id", "user_id"],
            ["applications.id", "applications.user_id"],
            ondelete="CASCADE",
        ),
        Index("ix_browser_commands_connection_state_seq", "connection_id", "state", "seq"),
    )

    connection_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    application_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    state: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'pending'")
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
