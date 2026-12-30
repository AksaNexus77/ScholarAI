"""Notification routes (Model 20).

Students read/unread their notifications and manage preferences. Admins/workers
create deduplicated notifications. Everything is owner-scoped; preferences gate
delivery.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.identity.public import CurrentUser, get_current_user, require_csrf
from scholar.modules.notifications.api.schemas import (
    CreateNotificationRequest,
    NotificationListResponse,
    NotificationResponse,
    PreferencesResponse,
    PreferencesUpdate,
)
from scholar.modules.notifications.application.service import NotificationService
from scholar.modules.notifications.infrastructure.models import Notification

router = APIRouter(tags=["notifications"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _service(request: Request, session: Session) -> NotificationService:
    return NotificationService(session)


def _response(notification: Notification) -> NotificationResponse:
    return NotificationResponse(
        id=notification.id,
        kind=notification.kind,
        ref=notification.ref,
        read_at=notification.read_at,
        created_at=notification.created_at,
    )


def _require_admin(user: CurrentUser) -> CurrentUser:
    if "admin" not in user.roles:
        from scholar.core.errors import ProblemException

        raise ProblemException(403, "forbidden_role", "An admin session is required.")
    return user


AdminDep = Annotated[CurrentUser, Depends(get_current_user), Depends(_require_admin)]


@router.get("/notifications", response_model=NotificationListResponse)
async def list_notifications(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> NotificationListResponse:
    """List the student's notifications (newest first)."""
    service = _service(request, session)
    items, total = service.list(
        user_id=current_user.id, unread_only=unread_only, limit=limit, offset=offset
    )
    # True unread count for the user.

    unread_total = session.scalar(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.read_at.is_(None),
        )
    )
    return NotificationListResponse(
        items=[_response(item) for item in items],
        total=total,
        unread=int(unread_total or 0),
    )


@router.post("/notifications/{notification_id}/read", response_model=NotificationResponse)
async def mark_read(
    notification_id: UUID,
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> NotificationResponse:
    """Mark one notification as read."""
    service = _service(request, session)
    notification = service.mark_read(user_id=current_user.id, notification_id=notification_id)
    if notification is None:
        from scholar.core.errors import ProblemException

        raise ProblemException(404, "notification_not_found", "Notification not found.")
    session.commit()
    return _response(notification)


@router.post("/notifications/read-all", response_model=dict[str, int])
async def mark_all_read(
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> dict[str, int]:
    """Mark all of the student's unread notifications as read."""
    service = NotificationService(session)
    count = service.mark_all_read(user_id=current_user.id)
    session.commit()
    return {"marked_read": count}


@router.get("/notifications/preferences", response_model=PreferencesResponse)
async def get_preferences(
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> PreferencesResponse:
    """Get the student's notification preferences."""
    prefs = NotificationService(session).get_preferences(user_id=current_user.id)
    return PreferencesResponse(
        email_enabled=prefs.email_enabled,
        in_app_enabled=prefs.in_app_enabled,
        deadline_reminders=prefs.deadline_reminders,
        verification_updates=prefs.verification_updates,
        expired_notices=prefs.expired_notices,
        application_updates=prefs.application_updates,
    )


@router.patch("/notifications/preferences", response_model=PreferencesResponse)
async def update_preferences(
    payload: PreferencesUpdate,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> PreferencesResponse:
    """Update the student's notification preferences."""
    updates = dict(payload.model_dump(exclude_unset=True))
    prefs = NotificationService(session).update_preferences(
        user_id=current_user.id, updates=updates
    )
    session.commit()
    return PreferencesResponse(
        email_enabled=prefs.email_enabled,
        in_app_enabled=prefs.in_app_enabled,
        deadline_reminders=prefs.deadline_reminders,
        verification_updates=prefs.verification_updates,
        expired_notices=prefs.expired_notices,
        application_updates=prefs.application_updates,
    )


@router.post("/admin/notifications", response_model=NotificationResponse, status_code=201)
async def create_notification(
    payload: CreateNotificationRequest,
    session: DB_SESSION_DEP,
    user: AdminDep,
    _csrf: CSRF_DEP,
) -> NotificationResponse:
    """Create a deduplicated notification for a user (admin/worker entry)."""
    service = NotificationService(session)
    notification = service.create(
        user_id=payload.user_id,
        kind=payload.kind,
        ref=payload.ref,
        dedupe_key=payload.dedupe_key,
    )
    if notification is None:
        # Suppressed by preferences: return a minimal 201-adjacent no-op by
        # re-reading nothing; the caller treats null as suppressed.
        from scholar.core.errors import ProblemException

        raise ProblemException(
            409,
            "notification_suppressed",
            "User preferences suppress this notification.",
        )
    session.commit()
    return _response(notification)
