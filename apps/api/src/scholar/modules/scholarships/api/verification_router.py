"""Scholarship verification and review-queue routes (Model 12).

Verification is deterministic and administrative: a cycle is only marked
verified when official evidence supports it. Students read verified and
needs-verification cycles; admins trigger re-verification and resolve review
items. Students never self-verify.
"""

from __future__ import annotations

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.identity.public import (
    CurrentUser,
    require_csrf,
)
from scholar.modules.scholarships.api.verification_schemas import (
    CycleVerificationResponse,
    ReviewItem,
    VerificationClaimIn,
    VerificationSourceIn,
)
from scholar.modules.scholarships.application.verification_service import (
    VerificationService,
)
from scholar.modules.scholarships.infrastructure.models import (
    ScholarshipCycle,
    ScholarshipSource,
    VerificationReview,
)

router = APIRouter(tags=["verification"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _verification_service(request: Request, session: Session) -> VerificationService:
    return VerificationService(session)


def get_current_account(
    request: Request,
    session: DB_SESSION_DEP,
) -> CurrentUser:
    """Resolve any authenticated account (any role) for admin endpoints."""
    from scholar.core.errors import ProblemException
    from scholar.modules.identity.application.service import AuthService

    access_token = request.cookies.get("scholar_session")
    if access_token is None:
        raise ProblemException(
            401, "invalid_or_revoked_token", "A session is required."
        )
    auth = cast(AuthService, request.app.state.auth_service)
    context = auth.get_session(session, access_token)
    return CurrentUser(id=context.user.id, email=context.user.email, roles=context.user.roles)


def _require_admin(user: CurrentUser) -> CurrentUser:
    if "admin" not in user.roles:
        from scholar.core.errors import ProblemException

        raise ProblemException(403, "forbidden_role", "An admin session is required.")
    return user


AdminDep = Annotated[CurrentUser, Depends(get_current_account)]
AccountDep = Annotated[CurrentUser, Depends(get_current_account)]


def _cycle_response(session: Session, cycle_id: UUID) -> CycleVerificationResponse:
    cycle = session.get(ScholarshipCycle, cycle_id)
    if cycle is None:
        from scholar.core.errors import ProblemException

        raise ProblemException(404, "cycle_not_found", "Scholarship cycle not found.")
    reviews = list(
        session.scalars(
            select(VerificationReview)
            .where(VerificationReview.cycle_id == cycle_id)
            .order_by(VerificationReview.created_at.desc())
        )
    )
    return CycleVerificationResponse(
        id=cycle.id,
        funding_status=cycle.funding_status,
        verified_status=cycle.verified_status,
        verified_at=cycle.verified_at,
        last_checked_at=cycle.last_checked_at,
        revision=cycle.revision,
        reviews=[
            ReviewItem(
                id=review.id,
                cycle_id=review.cycle_id,
                reason=review.reason,
                status=review.status,
                claim_id=review.claim_id,
            )
            for review in reviews
        ],
    )


@router.post(
    "/admin/cycles/{cycle_id}/verify",
    response_model=CycleVerificationResponse,
    status_code=202,
)
async def verify_cycle(
    cycle_id: UUID,
    request: Request,
    session: DB_SESSION_DEP,
    user: AdminDep,
    _csrf: CSRF_DEP,
) -> CycleVerificationResponse:
    """Re-verify a cycle from its stored official sources and claims."""
    _require_admin(user)
    service = _verification_service(request, session)
    service.evaluate(cycle_id=cycle_id)
    session.commit()
    return _cycle_response(session, cycle_id)


@router.post(
    "/admin/cycles/{cycle_id}/sources",
    response_model=CycleVerificationResponse,
    status_code=201,
)
async def add_source(
    cycle_id: UUID,
    payload: VerificationSourceIn,
    request: Request,
    session: DB_SESSION_DEP,
    user: AdminDep,
    _csrf: CSRF_DEP,
) -> CycleVerificationResponse:
    """Register an official source snapshot for a cycle."""
    _require_admin(user)
    service = _verification_service(request, session)
    service.register_source(
        cycle_id=cycle_id,
        url=payload.url,
        official=payload.official,
        content=payload.content,
    )
    session.commit()
    return _cycle_response(session, cycle_id)


@router.post(
    "/admin/cycles/{cycle_id}/claims",
    response_model=CycleVerificationResponse,
    status_code=201,
)
async def add_claim(
    cycle_id: UUID,
    payload: VerificationClaimIn,
    request: Request,
    session: DB_SESSION_DEP,
    user: AdminDep,
    _csrf: CSRF_DEP,
) -> CycleVerificationResponse:
    """Attach an evidence-backed claim to the most recent official source."""
    _require_admin(user)
    service = _verification_service(request, session)
    sources = list(
        session.scalars(
            select(ScholarshipSource)
            .where(ScholarshipSource.cycle_id == cycle_id)
            .order_by(ScholarshipSource.fetched_at.desc())
        )
    )
    if not sources:
        from scholar.core.errors import ProblemException

        raise ProblemException(
            404, "source_not_found", "Register an official source before adding claims."
        )
    service.add_claim(
        cycle_id=cycle_id,
        source_id=sources[0].id,
        kind=payload.kind,
        value=payload.value,
        quote=payload.quote,
    )
    session.commit()
    return _cycle_response(session, cycle_id)


@router.get("/admin/review-queue", response_model=list[ReviewItem])
async def review_queue(
    session: DB_SESSION_DEP,
    user: AdminDep,
    cursor: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[ReviewItem]:
    """List open verification review items (no document contents)."""
    _require_admin(user)
    reviews = list(
        session.scalars(
            select(VerificationReview)
            .where(VerificationReview.status == "open")
            .order_by(VerificationReview.created_at.desc())
            .offset(cursor)
            .limit(limit)
        )
    )
    return [
        ReviewItem(
            id=review.id,
            cycle_id=review.cycle_id,
            reason=review.reason,
            status=review.status,
            claim_id=review.claim_id,
        )
        for review in reviews
    ]


@router.get("/cycles/{cycle_id}", response_model=CycleVerificationResponse)
async def get_cycle_verification(
    cycle_id: UUID,
    session: DB_SESSION_DEP,
    user: AccountDep,
) -> CycleVerificationResponse:
    """Return verification state for a cycle (any authenticated account)."""
    return _cycle_response(session, cycle_id)