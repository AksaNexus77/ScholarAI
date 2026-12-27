"""Scholarship discovery routes (Model 11).

Candidates are always returned as unverified until Model 12 verification marks
them. All reads are owner-scoped; the official-source registry is readable by
students and written by administrative/worker flows.
"""

from __future__ import annotations

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.identity.public import (
    CurrentUser,
    get_current_user,
    require_csrf,
)
from scholar.modules.scholarships.api.discovery_schemas import (
    DiscoveryListResponse,
    DiscoveryRequest,
    DiscoveryRunResponse,
    IngestCandidatesRequest,
    OfficialSourceListResponse,
)
from scholar.modules.scholarships.application.discovery_service import (
    CandidateDraft,
    DiscoveryService,
)

router = APIRouter(tags=["discovery"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _discovery_service(request: Request) -> DiscoveryService:
    return cast(DiscoveryService, request.app.state.discovery_service)


def _run_response(
    service: DiscoveryService, session: Session, run_id: UUID, user_id: UUID
) -> DiscoveryRunResponse:
    run = service.list_run(session, run_id=run_id, user_id=user_id)
    if run is None:
        from scholar.core.errors import ProblemException

        raise ProblemException(404, "discovery_run_not_found", "Discovery run not found.")
    return DiscoveryRunResponse(**run)


@router.get("/discovery/sources", response_model=OfficialSourceListResponse)
async def list_sources(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> OfficialSourceListResponse:
    """List registered official source domains."""
    sources = _discovery_service(request).list_sources(session)
    return OfficialSourceListResponse(sources=sources)


@router.post("/discovery/runs", response_model=DiscoveryRunResponse, status_code=202)
async def start_discovery(
    payload: DiscoveryRequest,
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> DiscoveryRunResponse:
    """Queue a discovery run for the student's preferred fields."""
    started = _discovery_service(request).start_run(
        session,
        user_id=current_user.id,
        scope=payload.scope,
    )
    run_id = UUID(str(started["id"]))
    return _run_response(
        _discovery_service(request), session, run_id, current_user.id
    )


@router.get("/discovery/runs", response_model=DiscoveryListResponse)
async def list_runs(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    cursor: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
) -> DiscoveryListResponse:
    """List the student's discovery runs."""
    items, total = _discovery_service(request).list_runs(
        session, user_id=current_user.id, offset=cursor, limit=limit
    )
    next_cursor = cursor + len(items) if cursor + len(items) < total else None
    return DiscoveryListResponse(
        runs=[DiscoveryRunResponse(**item) for item in items],
        next_cursor=next_cursor,
    )


@router.get("/discovery/runs/{run_id}", response_model=DiscoveryRunResponse)
async def get_run(
    run_id: UUID,
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> DiscoveryRunResponse:
    """Return one discovery run and its candidates for the owner."""
    return _run_response(
        _discovery_service(request), session, run_id, current_user.id
    )


@router.post(
    "/discovery/runs/{run_id}/candidates",
    response_model=DiscoveryRunResponse,
    status_code=202,
)
async def ingest_candidates(
    run_id: UUID,
    payload: IngestCandidatesRequest,
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> DiscoveryRunResponse:
    """Ingest extracted candidates into a run.

    Entry point for scheduled research workers and the verification pipeline.
    Requires a student session plus CSRF so unauthenticated callers cannot
    poison a run; production workers call the service directly.
    """
    service = _discovery_service(request)
    if service.list_run(session, run_id=run_id, user_id=current_user.id) is None:
        from scholar.core.errors import ProblemException

        raise ProblemException(404, "discovery_run_not_found", "Discovery run not found.")
    service.execute(
        session,
        run_id=run_id,
        user_id=current_user.id,
        candidates=[
            CandidateDraft(
                title=candidate.title,
                url=candidate.url,
                source_type=candidate.source_type,
                country=candidate.country,
                degree_level=candidate.degree_level,
                funding_status=candidate.funding_status,
            )
            for candidate in payload.candidates
        ],
    )
    return _run_response(service, session, run_id, current_user.id)