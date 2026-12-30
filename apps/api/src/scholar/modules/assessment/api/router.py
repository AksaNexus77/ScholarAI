"""Eligibility assessment routes (Model 13).

A student assesses themselves against a scholarship cycle. The result is
deterministic for a given input hash; missing information is reported and
never treated as eligibility. Assessment reads the caller's own data only.
"""

from __future__ import annotations

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.assessment.api.schemas import (
    AssessmentResponse,
    AssessRequest,
    MissingItem,
)
from scholar.modules.assessment.application.service import EligibilityService
from scholar.modules.assessment.domain.rules import StudentFact
from scholar.modules.documents.infrastructure.models import StudentDocument
from scholar.modules.identity.public import (
    CurrentUser,
    get_current_user,
    require_csrf,
)
from scholar.modules.profiles.infrastructure.models import (
    AcademicRecord,
    LanguageQualification,
    StudentProfile,
)

router = APIRouter(tags=["assessment"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _assessment_service(request: Request, session: Session) -> EligibilityService:
    return EligibilityService(session)


def _first_score(scores: object) -> float | None:
    if isinstance(scores, dict):
        for key in ("overall", "total", "score"):
            value = scores.get(key)
            if isinstance(value, (int, float)):
                return float(value)
    if isinstance(scores, list) and scores and isinstance(scores[0], (int, float)):
        return float(scores[0])
    return None


def _student_facts(
    session: Session,
    user_id: UUID,
    overrides: AssessRequest | None = None,
) -> StudentFact:
    """Gather the caller's facts from their profile, records, languages, and documents."""
    profile = session.scalar(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    )
    nationality = (
        overrides.nationality
        if overrides is not None and overrides.nationality is not None
        else (profile.nationality if profile is not None else None)
    )

    latest = session.scalar(
        select(AcademicRecord)
        .where(AcademicRecord.user_id == user_id)
        .order_by(AcademicRecord.end_date.desc())
        .limit(1)
    )
    degree_level = (
        overrides.degree_level
        if overrides is not None and overrides.degree_level is not None
        else (latest.level if latest is not None else None)
    )
    gpa = (
        overrides.gpa
        if overrides is not None and overrides.gpa is not None
        else (float(latest.grade) if latest is not None and latest.grade is not None else None)
    )
    gpa_scale = (
        overrides.gpa_scale
        if overrides is not None and overrides.gpa_scale is not None
        else (float(latest.scale) if latest is not None and latest.scale is not None else None)
    )

    language_tests: list[dict[str, object]] = [
        {
            "test": qualification.test,
            "score": (
                float(qualification.overall_score)
                if qualification.overall_score is not None
                else _first_score(qualification.scores)
            ),
            "expires_on": (
                qualification.expires_on.isoformat() if qualification.expires_on else None
            ),
        }
        for qualification in session.scalars(
            select(LanguageQualification).where(LanguageQualification.user_id == user_id)
        )
    ]

    has_documents = (
        overrides.has_documents
        if overrides is not None
        else (
            session.scalar(
                select(StudentDocument.id)
                .where(StudentDocument.user_id == user_id)
                .limit(1)
            )
            is not None
        )
    )

    fields = list(overrides.fields) if overrides is not None else []

    return StudentFact(
        nationality=nationality,
        degree_level=degree_level,
        fields=fields,
        language_tests=language_tests,
        has_documents=has_documents,
        gpa=gpa,
        gpa_scale=gpa_scale,
    )


def _to_response(result: dict[str, object]) -> AssessmentResponse:
    return AssessmentResponse(
        id=UUID(str(result["id"])),
        cycle_id=UUID(str(result["cycle_id"])),
        result=str(result["result"]),
        criteria=cast(dict[str, object], result["criteria"]),
        missing_information=[
            MissingItem(**item)
            for item in cast(list[dict[str, object]], result["missing_information"])
        ],
        input_hash=str(result["input_hash"]),
    )


@router.post("/cycles/{cycle_id}/assess", response_model=AssessmentResponse)
async def assess_cycle(
    cycle_id: UUID,
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
    payload: AssessRequest | None = None,
) -> AssessmentResponse:
    """Assess the caller against a cycle and persist the result."""
    service = EligibilityService(session)
    facts = _student_facts(session, current_user.id, payload)
    result = service.evaluate(
        user_id=current_user.id,
        cycle_id=cycle_id,
        student=facts,
    )
    session.commit()
    return _to_response(result)


@router.get("/assessments/{assessment_id}", response_model=AssessmentResponse)
async def get_assessment(
    assessment_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> AssessmentResponse:
    """Return one of the caller's assessments."""
    from scholar.modules.assessment.infrastructure.models import EligibilityAssessment

    assessment = session.scalar(
        select(EligibilityAssessment).where(
            EligibilityAssessment.id == assessment_id,
            EligibilityAssessment.user_id == current_user.id,
        )
    )
    if assessment is None:
        from scholar.core.errors import ProblemException

        raise ProblemException(404, "assessment_not_found", "Assessment not found.")
    missing: list[dict[str, object]] = list(assessment.missing_information)
    return AssessmentResponse(
        id=assessment.id,
        cycle_id=assessment.cycle_id,
        result=assessment.result,
        criteria=assessment.criteria,
        missing_information=[MissingItem(**item) for item in missing],
        input_hash=assessment.input_hash,
    )