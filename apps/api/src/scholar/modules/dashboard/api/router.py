"""Dashboard routes (Model 19).

All endpoints return real, owner-scoped data read from the platform's modules.
Protected (authenticated) routes; empty sections are explicit, not fake data.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.dashboard.api.schemas import (
    AgentActivityResponse,
    ApplicationsResponse,
    BrowserConnectionResponse,
    MatchesResponse,
    NotificationsResponse,
    OverviewResponse,
)
from scholar.modules.dashboard.application.service import DashboardService
from scholar.modules.identity.public import CurrentUser, get_current_user

router = APIRouter(tags=["dashboard"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]


def _service(session: Session) -> DashboardService:
    return DashboardService(session)


@router.get("/dashboard/overview", response_model=OverviewResponse)
async def overview(
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> OverviewResponse:
    """Aggregate the student's dashboard overview from real data."""
    data = _service(session).overview(user_id=current_user.id)
    return OverviewResponse(**data)


@router.get("/dashboard/matches", response_model=MatchesResponse)
async def dashboard_matches(
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> MatchesResponse:
    """List the student's matches (real data)."""
    return MatchesResponse(**_service(session).matches(user_id=current_user.id))


@router.get("/dashboard/applications", response_model=ApplicationsResponse)
async def dashboard_applications(
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> ApplicationsResponse:
    """List the student's applications (real data)."""
    return ApplicationsResponse(
        **_service(session).applications(user_id=current_user.id)
    )


@router.get("/dashboard/notifications", response_model=NotificationsResponse)
async def dashboard_notifications(
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> NotificationsResponse:
    """List the student's notifications (real data)."""
    return NotificationsResponse(
        **_service(session).notifications(user_id=current_user.id)
    )


@router.get("/dashboard/agents", response_model=AgentActivityResponse)
async def dashboard_agents(
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> AgentActivityResponse:
    """List the student's AI agent activity (real data)."""
    return AgentActivityResponse(
        **_service(session).agent_activity(user_id=current_user.id)
    )


@router.get("/dashboard/browser", response_model=BrowserConnectionResponse)
async def dashboard_browser(
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> BrowserConnectionResponse:
    """Return the student's browser connection state (real data)."""
    connection = _service(session).browser_connection(user_id=current_user.id)
    return BrowserConnectionResponse(**connection)