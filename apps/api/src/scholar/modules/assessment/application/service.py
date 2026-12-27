"""Eligibility assessment use cases (Model 13).

Builds the requirement set for a cycle from its verified requirements and
claims, gathers the student's facts from their profile/records, runs the
deterministic rules, and persists an assessment keyed by an input hash so the
same inputs always yield the same stored result. Missing information is
explicit and never treated as eligibility.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.assessment.domain.rules import (
    CriterionResult,
    Requirement,
    StudentFact,
    evaluate_requirement,
    overall_status,
)
from scholar.modules.assessment.infrastructure.models import EligibilityAssessment
from scholar.modules.scholarships.infrastructure.models import (
    ScholarshipCycle,
    ScholarshipRequirement,
)


def _hash_inputs(payload: dict[str, object]) -> str:
    """Return a deterministic SHA-256 of the assessment inputs."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class EligibilityService:
    """Evaluate a student against a cycle's requirements deterministically."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _get_cycle(self, cycle_id: uuid.UUID) -> ScholarshipCycle:
        cycle = self._session.get(ScholarshipCycle, cycle_id)
        if cycle is None:
            raise ProblemException(404, "cycle_not_found", "Scholarship cycle not found.")
        return cycle

    def _requirements(self, cycle: ScholarshipCycle) -> list[Requirement]:
        requirements = list(
            self._session.scalars(
                select(ScholarshipRequirement)
                .where(ScholarshipRequirement.cycle_id == cycle.id)
                .order_by(ScholarshipRequirement.kind)
            )
        )
        return [Requirement(kind=r.kind, rule=r.rule, mandatory=r.mandatory) for r in requirements]

    def evaluate(
        self,
        *,
        user_id: uuid.UUID,
        cycle_id: uuid.UUID,
        student: StudentFact,
        now: datetime | None = None,
    ) -> dict[str, object]:
        """Evaluate and persist the assessment for a user/cycle.

        Returns the persisted assessment summary. Re-evaluation with identical
        inputs updates the existing row in place; the input hash is deterministic.
        """
        now = now or datetime.now(UTC)
        cycle = self._get_cycle(cycle_id)
        requirements = self._requirements(cycle)

        # Only a verified cycle establishes its requirements; otherwise the
        # assessment is ``unknown`` with a needs_verification criterion.
        cycle_verified = cycle.verified_status == "verified"

        criteria: list[CriterionResult] = [
            evaluate_requirement(requirement, student, cycle_verified=cycle_verified)
            for requirement in requirements
        ]
        # If the cycle has no explicit requirements, fall back to funding-driven
        # signals so the assessment is never silently empty-and-passing.
        if not criteria:
            criteria = [
                CriterionResult(
                    "eligibility",
                    "insufficient_information",
                    "No requirements defined.",
                )
            ]

        result = overall_status(criteria)
        missing = [
            {"kind": c.kind, "missing": c.missing, "reason": c.reason}
            for c in criteria
            if c.missing is not None
        ]

        payload = {
            "user_id": str(user_id),
            "cycle_id": str(cycle_id),
            "student": {
                "nationality": student.nationality,
                "degree_level": student.degree_level,
                "fields": student.fields,
                "language_tests": student.language_tests,
                "has_documents": student.has_documents,
                "gpa": student.gpa,
                "gpa_scale": student.gpa_scale,
            },
            "requirements": [
                {"kind": r.kind, "rule": r.rule, "mandatory": r.mandatory}
                for r in requirements
            ],
            "cycle_verified": cycle_verified,
        }
        input_hash = _hash_inputs(payload)

        existing = self._session.scalars(
            select(EligibilityAssessment).where(
                EligibilityAssessment.user_id == user_id,
                EligibilityAssessment.cycle_id == cycle_id,
            )
        ).first()
        if existing is not None and existing.input_hash == input_hash:
            existing.assessed_at = now
            self._session.flush()
            return self._summary(existing, criteria)

        assessment = EligibilityAssessment(
            user_id=user_id,
            cycle_id=cycle_id,
            result=result,
            criteria={
                "overall": result,
                "items": [
                    {"kind": c.kind, "status": c.status, "reason": c.reason}
                    for c in criteria
                ],
            },
            missing_information=missing,
            input_hash=input_hash,
            assessed_at=now,
        )
        self._session.add(assessment)
        self._session.flush()
        return self._summary(assessment, criteria)

    @staticmethod
    def _summary(
        assessment: EligibilityAssessment,
        criteria: list[CriterionResult],
    ) -> dict[str, object]:
        return {
            "id": str(assessment.id),
            "cycle_id": str(assessment.cycle_id),
            "result": assessment.result,
            "criteria": {
                "overall": assessment.result,
                "items": [
                    {"kind": c.kind, "status": c.status, "reason": c.reason}
                    for c in criteria
                ],
            },
            "missing_information": assessment.missing_information,
            "input_hash": assessment.input_hash,
        }