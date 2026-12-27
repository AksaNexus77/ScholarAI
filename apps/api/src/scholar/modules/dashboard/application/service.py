"""Dashboard data aggregation (Model 19).

Returns real, read-only data from the platform's existing services/tables for
the authenticated student. There is no fabricated or placeholder business data:
empty sections return explicit empty states with counts, and each field is
sourced from the corresponding module.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from scholar.modules.ai.infrastructure.models import AgentWorkflow
from scholar.modules.applications.infrastructure.models import Application
from scholar.modules.assessment.infrastructure.models import (
    EligibilityAssessment,
    ScholarshipMatch,
)
from scholar.modules.browser.infrastructure.models import BrowserConnection
from scholar.modules.notifications.infrastructure.models import Notification
from scholar.modules.profiles.infrastructure.models import StudentProfile


def _count(session: Session, table: Any, where: Any) -> int:
    return int(
        session.scalar(select(func.count()).select_from(table).where(where)) or 0
    )


class DashboardService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def overview(self, *, user_id: uuid.UUID) -> dict[str, object]:
        session = self._session
        profile = session.scalar(
            select(StudentProfile).where(StudentProfile.user_id == user_id)
        )
        notifications, _ = self._notifications(user_id)
        unread = session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.read_at.is_(None),
            )
        )
        return {
            "profile": {
                "exists": profile is not None,
                "has_nationality": getattr(profile, "nationality", None) is not None
                if profile is not None
                else False,
            },
            "counts": {
                "assessments": _count(
                    session,
                    EligibilityAssessment,
                    EligibilityAssessment.user_id == user_id,
                ),
                "matches": _count(
                    session, ScholarshipMatch, ScholarshipMatch.user_id == user_id
                ),
                "applications": _count(
                    session, Application, Application.user_id == user_id
                ),
                "workflows": _count(
                    session, AgentWorkflow, AgentWorkflow.user_id == user_id
                ),
                "browser_connections": _count(
                    session,
                    BrowserConnection,
                    BrowserConnection.user_id == user_id,
                ),
                "notifications": _count(
                    session, Notification, Notification.user_id == user_id
                ),
            },
            "unread_notifications": int(unread or 0),
            "recent_notifications": [
                {
                    "id": str(n.id),
                    "kind": n.kind,
                    "read": n.read_at is not None,
                    "created_at": n.created_at.isoformat(),
                }
                for n in notifications[:5]
            ],
        }

    def _notifications(
        self, user_id: uuid.UUID, limit: int = 50
    ) -> tuple[list[Notification], int]:
        rows = list(
            self._session.scalars(
                select(Notification)
                .where(Notification.user_id == user_id)
                .order_by(Notification.created_at.desc())
                .limit(limit)
            )
        )
        total = _count(
            self._session, Notification, Notification.user_id == user_id
        )
        return rows, total

    def matches(self, *, user_id: uuid.UUID, limit: int = 50) -> dict[str, object]:
        rows = list(
            self._session.scalars(
                select(ScholarshipMatch)
                .where(ScholarshipMatch.user_id == user_id)
                .order_by(ScholarshipMatch.score.desc())
                .limit(limit)
            )
        )
        return {
            "matches": [
                {
                    "id": str(m.id),
                    "assessment_id": str(m.assessment_id),
                    "score": float(m.score),
                }
                for m in rows
            ],
            "count": len(rows),
        }

    def applications(self, *, user_id: uuid.UUID, limit: int = 50) -> dict[str, object]:
        rows = list(
            self._session.scalars(
                select(Application)
                .where(Application.user_id == user_id)
                .order_by(Application.created_at.desc())
                .limit(limit)
            )
        )
        return {
            "applications": [
                {"id": str(a.id), "cycle_id": str(a.cycle_id), "status": a.status}
                for a in rows
            ],
            "count": len(rows),
        }

    def notifications(self, *, user_id: uuid.UUID, limit: int = 50) -> dict[str, object]:
        rows, total = self._notifications(user_id, limit=limit)
        return {
            "items": [
                {
                    "id": str(n.id),
                    "kind": n.kind,
                    "read": n.read_at is not None,
                    "created_at": n.created_at.isoformat(),
                }
                for n in rows
            ],
            "total": total,
        }

    def agent_activity(self, *, user_id: uuid.UUID, limit: int = 20) -> dict[str, object]:
        rows = list(
            self._session.scalars(
                select(AgentWorkflow)
                .where(AgentWorkflow.user_id == user_id)
                .order_by(AgentWorkflow.created_at.desc())
                .limit(limit)
            )
        )
        return {
            "workflows": [
                {
                    "id": str(w.id),
                    "kind": w.kind,
                    "status": w.status,
                    "tokens": w.tokens,
                    "created_at": w.created_at.isoformat(),
                }
                for w in rows
            ],
            "count": len(rows),
        }

    def browser_connection(self, *, user_id: uuid.UUID) -> dict[str, object]:
        connection = self._session.scalar(
            select(BrowserConnection)
            .where(BrowserConnection.user_id == user_id)
            .order_by(BrowserConnection.created_at.desc())
            .limit(1)
        )
        if connection is None or connection.revoked_at is not None:
            return {"connected": False}
        return {
            "connected": True,
            "id": str(connection.id),
            "last_seen_at": connection.last_seen_at.isoformat()
            if connection.last_seen_at
            else None,
        }