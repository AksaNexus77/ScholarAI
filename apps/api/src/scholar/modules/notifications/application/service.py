"""Notification use cases (Model 20).

Notifications are deduplicated per user via ``dedupe_key`` and gated by the
user's preferences (channel and category). Creating a notification never
duplicates; marking read/unread is per-user; preferences control in-app and
email delivery and deadline/verification/expiry/application categories.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.notifications.infrastructure.models import (
    Notification,
    NotificationPreference,
)

KIND_CATEGORY = {
    "deadline_upcoming": "deadline_reminders",
    "verification_changes": "verification_updates",
    "expired_opportunity": "expired_notices",
    "application_update": "application_updates",
}
SUPPORTED_KINDS = frozenset(
    {
        "new_match",
        "missing_document",
        "missing_information",
        "deadline_upcoming",
        "application_update",
        "ready_for_approval",
        "browser_connection_problem",
        "verification_changes",
        "expired_opportunity",
    }
)


def _category_for(kind: str) -> str | None:
    return KIND_CATEGORY.get(kind)


class NotificationService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _preferences(self, user_id: uuid.UUID) -> NotificationPreference | None:
        return self._session.scalar(
            select(NotificationPreference).where(NotificationPreference.user_id == user_id)
        )

    def _wants_in_app(self, user_id: uuid.UUID, kind: str) -> bool:
        prefs = self._preferences(user_id)
        if prefs is None:
            return True  # default: in-app on
        if not prefs.in_app_enabled:
            return False
        category = _category_for(kind)
        if category is None:
            return True
        return bool(getattr(prefs, category))

    def create_or_get(
        self,
        *,
        user_id: uuid.UUID,
        kind: str,
        ref: dict[str, object],
        dedupe_key: str,
    ) -> tuple[Notification | None, bool]:
        """Return ``(notification, created)`` for a deduplicated notification.

        ``notification`` is None when user preferences suppress it. ``created``
        is True only when a new row was written; False means an existing row
        matched the dedupe key.
        """
        if kind not in SUPPORTED_KINDS:
            raise ProblemException(
                422, "invalid_notification_kind", "Unsupported notification kind."
            )
        existing = self._session.scalar(
            select(Notification).where(
                Notification.user_id == user_id,
                Notification.dedupe_key == dedupe_key,
            )
        )
        if existing is not None:
            return existing, False
        if not self._wants_in_app(user_id, kind):
            return None, False
        notification = Notification(
            user_id=user_id,
            kind=kind,
            ref=ref,
            dedupe_key=dedupe_key,
        )
        self._session.add(notification)
        self._session.flush()
        return notification, True

    def create(
        self,
        *,
        user_id: uuid.UUID,
        kind: str,
        ref: dict[str, object],
        dedupe_key: str,
    ) -> Notification | None:
        """Create a deduplicated notification if the user wants it.

        Returns None when the user's preferences suppress this kind/channel, or
        the existing notification when an identical dedupe_key already exists.
        """
        notification, _created = self.create_or_get(
            user_id=user_id, kind=kind, ref=ref, dedupe_key=dedupe_key
        )
        return notification

    def list(
        self,
        *,
        user_id: uuid.UUID,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Notification], int]:
        """List a user's notifications with a total count."""
        filters = [Notification.user_id == user_id]
        if unread_only:
            filters.append(Notification.read_at.is_(None))
        total = int(
            self._session.scalar(select(func.count()).select_from(Notification).where(*filters))
            or 0
        )
        items = list(
            self._session.scalars(
                select(Notification)
                .where(*filters)
                .order_by(Notification.created_at.desc())
                .offset(offset)
                .limit(limit)
            )
        )
        return items, total

    def mark_read(self, *, user_id: uuid.UUID, notification_id: uuid.UUID) -> Notification | None:
        notification = self._session.scalar(
            select(Notification).where(
                Notification.id == notification_id, Notification.user_id == user_id
            )
        )
        if notification is None:
            return None
        notification.read_at = datetime.now(UTC)
        self._session.flush()
        return notification

    def mark_all_read(self, *, user_id: uuid.UUID) -> int:
        rows = list(
            self._session.scalars(
                select(Notification).where(
                    Notification.user_id == user_id,
                    Notification.read_at.is_(None),
                )
            )
        )
        now = datetime.now(UTC)
        for row in rows:
            row.read_at = now
        self._session.flush()
        return len(rows)

    def get_preferences(self, *, user_id: uuid.UUID) -> NotificationPreference:
        prefs = self._preferences(user_id)
        if prefs is None:
            prefs = NotificationPreference(user_id=user_id)
            self._session.add(prefs)
            self._session.flush()
        return prefs

    def update_preferences(
        self,
        *,
        user_id: uuid.UUID,
        updates: dict[str, object],
    ) -> NotificationPreference:
        prefs = self.get_preferences(user_id=user_id)
        allowed = {
            "email_enabled",
            "in_app_enabled",
            "deadline_reminders",
            "verification_updates",
            "expired_notices",
            "application_updates",
        }
        for key, value in updates.items():
            if key not in allowed:
                raise ProblemException(422, "invalid_preference", f"Unknown preference: {key}")
            if not isinstance(value, bool):
                raise ProblemException(422, "invalid_preference", f"{key} must be a boolean.")
            setattr(prefs, key, value)
        self._session.flush()
        return prefs
