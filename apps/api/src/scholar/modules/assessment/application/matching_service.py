"""Matching use cases (Model 14).

Ranks a student's assessed opportunities by a transparent score, gated by
eligibility. Matching never mutates preferences; it only reads them. A
re-evaluation recomputes matches after profile/preference changes and is
idempotent per assessment.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.assessment.domain.matching import (
    MatchingInputs,
    compute_match,
)
from scholar.modules.assessment.infrastructure.models import EligibilityAssessment, ScholarshipMatch
from scholar.modules.profiles.infrastructure.models import PreferredField, StudentProfile
from scholar.modules.scholarships.infrastructure.models import (
    Scholarship,
    ScholarshipCycle,
    ScholarshipField,
)


@dataclass(frozen=True)
class MatchDTO:
    """A persisted or computed match."""

    id: uuid.UUID | None
    assessment_id: uuid.UUID
    cycle_id: uuid.UUID
    score: int
    outcome: str
    reasons: list[str]
    missing: list[str]


class MatchingService:
    """Eligibility-aware ranking for a student's assessments."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _preferred_fields(self, user_id: uuid.UUID) -> tuple[set[str], list[str]]:
        preferences = list(
            self._session.scalars(
                select(PreferredField).where(PreferredField.user_id == user_id)
            )
        )
        field_ids = {str(p.field_id) for p in preferences if p.field_id is not None}
        custom_texts = [p.custom_text for p in preferences if p.custom_text is not None]
        return field_ids, custom_texts

    def _cycle_fields(self, cycle: ScholarshipCycle) -> set[str]:
        rows = list(
            self._session.scalars(
                select(ScholarshipField.field_id)
                .join(Scholarship, Scholarship.id == ScholarshipField.scholarship_id)
                .where(Scholarship.id == cycle.scholarship_id)
            )
        )
        return {str(row) for row in rows}

    def evaluate(
        self,
        *,
        user_id: uuid.UUID,
        assessment_id: uuid.UUID,
        prefers_full_funding: bool = True,
    ) -> MatchDTO:
        """Compute and persist the match for one assessment."""
        assessment = self._session.scalar(
            select(EligibilityAssessment).where(
                EligibilityAssessment.id == assessment_id,
                EligibilityAssessment.user_id == user_id,
            )
        )
        if assessment is None:
            raise ProblemException(404, "assessment_not_found", "Assessment not found.")
        cycle = self._session.get(ScholarshipCycle, assessment.cycle_id)
        if cycle is None:
            raise ProblemException(404, "cycle_not_found", "Scholarship cycle not found.")

        preferred_ids, _custom = self._preferred_fields(user_id)
        covered = self._cycle_fields(cycle)
        scholarship = self._session.get(Scholarship, cycle.scholarship_id)

        inputs = MatchingInputs(
            eligible=assessment.result == "eligible",
            assessment_known=True,
            preferred_field_ids=preferred_ids,
            scholarship_field_ids=covered,
            country=getattr(scholarship, "country", None),
            student_country=profile_country(self._session, user_id),
            funding_status=cycle.funding_status,
            prefers_full_funding=prefers_full_funding,
        )
        result = compute_match(inputs)

        existing = self._session.scalar(
            select(ScholarshipMatch).where(
                ScholarshipMatch.user_id == user_id,
                ScholarshipMatch.assessment_id == assessment_id,
            )
        )
        if existing is not None:
            existing.score = Decimal(result.score)
            existing.reasons = {
                "outcome": result.outcome,
                "reasons": result.reasons,
                "missing": result.missing,
            }
            self._session.flush()
            match_id = existing.id
        else:
            match = ScholarshipMatch(
                user_id=user_id,
                assessment_id=assessment_id,
                score=Decimal(result.score),
                reasons={
                    "outcome": result.outcome,
                    "reasons": result.reasons,
                    "missing": result.missing,
                },
            )
            self._session.add(match)
            self._session.flush()
            match_id = match.id

        return MatchDTO(
            id=match_id,
            assessment_id=assessment_id,
            cycle_id=cycle.id,
            score=result.score,
            outcome=result.outcome,
            reasons=result.reasons,
            missing=result.missing,
        )

    def rank_all(self, *, user_id: uuid.UUID, min_score: int = 0) -> list[MatchDTO]:
        """List the user's matches ordered by score, optionally filtered."""
        matches = list(
            self._session.scalars(
                select(ScholarshipMatch)
                .where(ScholarshipMatch.user_id == user_id)
                .order_by(ScholarshipMatch.score.desc())
            )
        )
        # Load assessments/cycles for cycle ids.
        assessment_ids = {m.assessment_id for m in matches}
        assessments = (
            list(
                self._session.scalars(
                    select(EligibilityAssessment).where(
                        EligibilityAssessment.id.in_(assessment_ids)
                    )
                )
            )
            if assessment_ids
            else []
        )
        cycle_by_assessment = {a.id: a.cycle_id for a in assessments}
        result: list[MatchDTO] = []
        for match in matches:
            if match.score < min_score:
                continue
            raw_reasons = match.reasons if isinstance(match.reasons, dict) else {}
            reason_items = raw_reasons.get("reasons")
            missing_items = raw_reasons.get("missing")
            outcome = str(raw_reasons.get("outcome", "unknown"))
            result.append(
                MatchDTO(
                    id=match.id,
                    assessment_id=match.assessment_id,
                    cycle_id=cycle_by_assessment.get(match.assessment_id, uuid.UUID(int=0)),
                    score=int(match.score),
                    outcome=outcome,
                    reasons=list(reason_items) if isinstance(reason_items, list) else [],
                    missing=list(missing_items) if isinstance(missing_items, list) else [],
                )
            )
        return result

    def reevaluate(self, *, user_id: uuid.UUID) -> list[MatchDTO]:
        """Re-evaluate every assessment for a user (idempotent)."""
        assessments = list(
            self._session.scalars(
                select(EligibilityAssessment).where(EligibilityAssessment.user_id == user_id)
            )
        )
        results = [
            self.evaluate(user_id=user_id, assessment_id=assessment.id)
            for assessment in assessments
        ]
        self._session.flush()
        return results


def profile_country(session: Session, user_id: uuid.UUID) -> str | None:

    profile = session.scalar(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    )
    if profile is None:
        return None
    return getattr(profile, "residence", None) or getattr(profile, "country", None)