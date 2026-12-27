"""Deterministic eligibility rules (Model 13).

Pure functions, no I/O. Each requirement yields one of four criterion statuses:

* ``eligible`` — the student clearly meets it.
* ``ineligible`` — the student clearly fails it (hard disqualifier).
* ``insufficient_information`` — we lack data to judge (never a pass).
* ``needs_verification`` — the opportunity itself is unverified, so we cannot
  treat its requirements as established.

The overall assessment is ``ineligible`` if any hard requirement is
``ineligible``; ``eligible`` only when every hard requirement is ``eligible``
and there are no gaps; otherwise it is ``unknown`` (never silently eligible).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

CriterionStatus = Literal[
    "eligible",
    "ineligible",
    "insufficient_information",
    "needs_verification",
]

HARD_KINDS = ("nationality", "degree_level", "eligibility", "language", "documents")


@dataclass(frozen=True)
class Requirement:
    """A normalized scholarship requirement from a cycle."""

    kind: str
    rule: dict[str, object]
    mandatory: bool = True


@dataclass(frozen=True)
class StudentFact:
    """Normalized student facts used for evaluation (from profile/records)."""

    nationality: str | None = None
    degree_level: str | None = None
    fields: list[str] = field(default_factory=list)
    language_tests: list[dict[str, object]] = field(default_factory=list)
    has_documents: bool = False
    gpa: float | None = None
    gpa_scale: float | None = None


@dataclass(frozen=True)
class CriterionResult:
    """Outcome for one requirement."""

    kind: str
    status: CriterionStatus
    reason: str
    missing: str | None = None


def _as_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _matches(value: object, expected: object) -> bool:
    if isinstance(expected, list):
        return value in expected
    return value == expected


def evaluate_requirement(
    requirement: Requirement,
    student: StudentFact,
    *,
    cycle_verified: bool,
) -> CriterionResult:
    """Evaluate one requirement against the student's facts."""
    if not cycle_verified:
        return CriterionResult(
            requirement.kind,
            "needs_verification",
            "The opportunity is not verified, so requirements are not established.",
        )

    kind = requirement.kind
    rule = requirement.rule

    if kind == "nationality":
        allowed = rule.get("allow")
        if allowed is None:
            return CriterionResult(kind, "eligible", "No nationality restriction.")
        if student.nationality is None:
            return CriterionResult(
                kind, "insufficient_information", "Nationality is not in the profile.",
                missing="nationality",
            )
        if _matches(student.nationality, allowed):
            return CriterionResult(kind, "eligible", "Nationality is accepted.")
        return CriterionResult(kind, "ineligible", "Nationality is not accepted.")

    if kind == "degree_level":
        allowed = rule.get("allow") or rule.get("level")
        if allowed is None:
            return CriterionResult(kind, "eligible", "No degree-level restriction.")
        if student.degree_level is None:
            return CriterionResult(
                kind, "insufficient_information", "Degree level is not in the profile.",
                missing="degree_level",
            )
        if _matches(student.degree_level, allowed):
            return CriterionResult(kind, "eligible", "Degree level matches.")
        return CriterionResult(kind, "ineligible", "Degree level does not match.")

    if kind == "eligibility" and "degree_allow" in rule:
        if student.degree_level is None:
            return CriterionResult(
                kind, "insufficient_information", "Degree level is not in the profile.",
                missing="degree_level",
            )
        if _matches(student.degree_level, rule["degree_allow"]):
            return CriterionResult(kind, "eligible", "Degree level matches.")
        return CriterionResult(kind, "ineligible", "Degree level does not match.")

    if kind == "eligibility":
        minimum_gpa = rule.get("min_gpa")
        if minimum_gpa is None:
            return CriterionResult(kind, "eligible", "No GPA threshold.")
        if student.gpa is None or student.gpa_scale is None:
            return CriterionResult(
                kind, "insufficient_information", "GPA/scale is not in the profile.",
                missing="gpa",
            )
        if student.gpa_scale <= 0:
            return CriterionResult(
                kind, "insufficient_information", "Invalid GPA scale.",
                missing="gpa_scale",
            )
        normalized = student.gpa / student.gpa_scale * 100
        threshold = _as_float(minimum_gpa)
        if threshold is not None and normalized >= threshold:
            return CriterionResult(kind, "eligible", f"GPA {normalized:.1f} meets the threshold.")
        return CriterionResult(kind, "ineligible", f"GPA {normalized:.1f} is below the threshold.")

    if kind == "language":
        required = rule.get("test")
        minimum = rule.get("min_score")
        if required is None:
            return CriterionResult(kind, "eligible", "No language requirement.")
        if not student.language_tests:
            return CriterionResult(
                kind, "insufficient_information", "No language qualifications on file.",
                missing="language_qualified",
            )
        for test in student.language_tests:
            if test.get("test") != required:
                continue
            score = test.get("score")
            if score is None:
                continue
            score_value = _as_float(score)
            threshold = _as_float(minimum)
            if score_value is not None and (threshold is None or score_value >= threshold):
                expires = test.get("expires_on")
                if expires is not None:
                    from datetime import date

                    try:
                        if date.fromisoformat(str(expires)) < date.today():
                            continue
                    except ValueError:
                        continue
                return CriterionResult(kind, "eligible", "Language requirement is met.")
        return CriterionResult(kind, "ineligible", "Language requirement is not met.")

    if kind == "documents":
        required_raw = rule.get("require")
        required_docs = required_raw if isinstance(required_raw, list) else []
        if not required_docs:
            return CriterionResult(kind, "eligible", "No document requirement.")
        if not student.has_documents:
            return CriterionResult(
                kind, "insufficient_information", "No documents on file.",
                missing="documents",
            )
        provided_raw = rule.get("provided")
        provided_items = provided_raw if isinstance(provided_raw, list) else []
        provided = {str(item) for item in provided_items if item is not None}
        required_items = required_docs if isinstance(required_docs, list) else []
        missing_docs = [str(doc) for doc in required_items if str(doc) not in provided]
        if missing_docs:
            return CriterionResult(
                kind, "insufficient_information",
                "Required documents are missing.",
                missing="documents:" + ",".join(missing_docs),
            )
        return CriterionResult(kind, "eligible", "Required documents are present.")

    return CriterionResult(kind, "eligible", "No rule defined for this requirement.")


def overall_status(criteria: list[CriterionResult]) -> str:
    """Derive the coarse assessment result from criterion statuses.

    ``ineligible`` when any criterion is ineligible; ``eligible`` only when all
    criteria are eligible; otherwise ``unknown`` (unknown never becomes a pass).
    """
    if any(c.status == "ineligible" for c in criteria):
        return "ineligible"
    if all(c.status == "eligible" for c in criteria):
        return "eligible"
    return "unknown"