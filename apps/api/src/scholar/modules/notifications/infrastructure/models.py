"""In-app notification persistence."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from scholar.core.db import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, json_type


class Notification(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A deduplicated, user-visible notification."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('new_match', 'missing_document', 'missing_information', "
            "'deadline_upcoming', 'application_update', 'ready_for_approval', "
            "'browser_connection_problem', 'verification_changes', "
            "'expired_opportunity')",
            name="kind_valid",
        ),
        UniqueConstraint("user_id", "dedupe_key"),
        Index(
            "ix_notifications_user_read_created",
            "user_id",
            "read_at",
            text("created_at DESC"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    ref: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    dedupe_key: Mapped[str] = mapped_column(Text, nullable=False)


class NotificationPreference(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-user notification channel and category preferences."""

    __tablename__ = "notification_preferences"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_notification_preferences_user"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    email_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    in_app_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    deadline_reminders: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    verification_updates: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    expired_notices: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    application_updates: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
