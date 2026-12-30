"""Matching routes (Model 14).

Returns the student's ranked matches with scores, reasons, and missing
indicators. Matching is eligibility-gated and never mutates preferences.
Re-evaluation is idempotent per assessment and runs after profile/preference
changes.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.assessment.application.matching_service import MatchingService
from scholar.modules.assessment.infrastructure.models import (
    EligibilityAssessment,
    ScholarshipMatch,
)
from scholar.modules.identity.public import (
    CurrentUser,
    get_current_user,
    require_csrf,
)

router = APIRouter(tags=["matching"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _matching_service(request: Request, session: Session) -> MatchingService:
    return MatchingService(session)


def _to_dto(match: ScholarshipMatch, cycle_id: UUID) -> dict[str, object]:
    reasons = match.reasons if isinstance(match.reasons, dict) else {}
    reasons_value = reasons.get("reasons", [])
    missing_value = reasons.get("missing", [])
    return {
        "id": str(match.id),
        "assessment_id": str(match.assessment_id),
        "cycle_id": str(cycle_id),
        "score": int(match.score),
        "outcome": str(reasons.get("outcome", "unknown")),
        "reasons": list(reasons_value) if isinstance(reasons_value, list) else [],
        "missing": list(missing_value) if isinstance(missing_value, list) else [],
    }


@router.get("/matches")
async def list_matches(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    min_score: int = Query(default=0, ge=0, le=100),
) -> dict[str, object]:
    """List the student's ranked matches with scores and reasons."""
    service = _matching_service(request, session)
    matches = service.rank_all(user_id=current_user.id, min_score=min_score)
    items = [
        {
            "id": str(match.id),
            "assessment_id": str(match.assessment_id),
            "cycle_id": str(match.cycle_id),
            "score": match.score,
            "outcome": match.outcome,
            "reasons": match.reasons,
            "missing": match.missing,
        }
        for match in matches
    ]
    return {"matches": items, "count": len(items)}


@router.get("/matches/{match_id}")
async def get_match(
    match_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> dict[str, object]:
    """Return one of the student's matches."""
    match = session.scalar(
        select(ScholarshipMatch).where(
            ScholarshipMatch.id == match_id,
            ScholarshipMatch.user_id == current_user.id,
        )
    )
    if match is None:
        from scholar.core.errors import ProblemException

        raise ProblemException(404, "match_not_found", "Match not found.")
    assessment = session.get(EligibilityAssessment, match.assessment_id)
    cycle_id = assessment.cycle_id if assessment is not None else match.assessment_id
    return _to_dto(match, cycle_id)


@router.post("/assessments/{assessment_id}/match", status_code=201)
async def match_assessment(
    assessment_id: UUID,
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> dict[str, object]:
    """Compute/persist the match for one of the student's assessments."""
    service = _matching_service(request, session)
    match = service.evaluate(
        user_id=current_user.id, assessment_id=assessment_id
    )
    session.commit()
    return {
        "id": str(match.id),
        "assessment_id": str(match.assessment_id),
        "cycle_id": str(match.cycle_id),
        "score": match.score,
        "outcome": match.outcome,
        "reasons": match.reasons,
        "missing": match.missing,
    }


@router.post("/reevaluate", status_code=200)
async def reevaluate(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> dict[str, object]:
    """Re-evaluate all matches for the student (idempotent)."""
    service = _matching_service(request, session)
    matches = service.reevaluate(user_id=current_user.id)
    session.commit()
    return {"reevaluated": len(matches), "matches": [
        {
            "assessment_id": str(m.assessment_id),
            "cycle_id": str(m.cycle_id),
            "score": m.score,
            "outcome": m.outcome,
        }
        for m in matches
    ]}