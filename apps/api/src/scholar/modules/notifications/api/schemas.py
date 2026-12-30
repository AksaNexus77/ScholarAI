"""Pydantic contracts for notifications (Model 20)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

NotificationKind = Literal[
    "new_match",
    "missing_document",
    "missing_information",
    "deadline_upcoming",
    "application_update",
    "ready_for_approval",
    "browser_connection_problem",
    "verification_changes",
    "expired_opportunity",
]
Channel = Literal["in_app", "email"]


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: NotificationKind
    ref: dict[str, object]
    read_at: datetime | None
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread: int


class PreferencesResponse(BaseModel):
    email_enabled: bool
    in_app_enabled: bool
    deadline_reminders: bool
    verification_updates: bool
    expired_notices: bool
    application_updates: bool


class PreferencesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email_enabled: bool | None = None
    in_app_enabled: bool | None = None
    deadline_reminders: bool | None = None
    verification_updates: bool | None = None
    expired_notices: bool | None = None
    application_updates: bool | None = None


class CreateNotificationRequest(BaseModel):
    """Internal/admin trigger (used by workers); requires admin role."""

    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    kind: NotificationKind
    ref: dict[str, object] = Field(default_factory=dict)
    dedupe_key: str
