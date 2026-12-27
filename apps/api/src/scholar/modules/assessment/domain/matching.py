"""Matching rules (Model 14).

Pure scoring. Eligibility is a hard gate: an ineligible or unknown assessment
never becomes a match and never benefits from similarity. Among eligible
opportunities, a transparent weighted score combines preferred-field overlap,
country, funding preference, and academic fit, with the eligibility result
always dominating the final ranking label.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

MatchOutcome = Literal["matched", "ineligible", "unknown", "not_selected"]

# Weights are transparent and sum to 100 for the similarity components.
FIELD_WEIGHT = 40
COUNTRY_WEIGHT = 20
FUNDING_WEIGHT = 15
ACADEMIC_WEIGHT = 25

# A match is only surfaced when eligibility is positive and similarity is high
# enough; otherwise the opportunity is returned as not_selected with reasons.
MIN_MATCH_SCORE = 45


@dataclass(frozen=True)
class MatchingInputs:
    """Inputs for one matching decision."""

    eligible: bool
    assessment_known: bool
    preferred_field_ids: set[str] = field(default_factory=set)
    preferred_custom_texts: list[str] = field(default_factory=list)
    scholarship_field_ids: set[str] = field(default_factory=set)
    country: str | None = None
    student_country: str | None = None
    funding_status: str | None = None
    prefers_full_funding: bool = True


@dataclass(frozen=True)
class MatchResult:
    """Result of matching one opportunity."""

    score: int
    outcome: MatchOutcome
    reasons: list[str]
    missing: list[str]


def _overlap(preferred: set[str], covered: set[str]) -> float:
    if not preferred:
        return 0.0
    return len(preferred & covered) / len(preferred)


def _country_score(student: str | None, country: str | None) -> float:
    if student and country and student.lower() == country.lower():
        return 1.0
    return 0.0


def _funding_score(funding_status: str | None, prefers_full: bool) -> float:
    if funding_status is None:
        return 0.0
    if funding_status == "verified_fully_funded":
        return 1.0
    if funding_status == "funding_needs_verification":
        return 0.5
    if funding_status == "not_fully_funded":
        return 0.2 if prefers_full else 0.5
    return 0.0


def compute_match(inputs: MatchingInputs) -> MatchResult:
    """Compute the match score and outcome with eligibility hard-gated."""
    missing: list[str] = []
    reasons: list[str] = []

    # Hard eligibility gate: ineligible or unknown never becomes a match.
    if not inputs.eligible:
        if inputs.assessment_known:
            reasons.append("The student is not eligible for this opportunity.")
        else:
            reasons.append("Eligibility is not established.")
            missing.append("eligibility")
        outcome: MatchOutcome = "ineligible" if inputs.assessment_known else "unknown"
        return MatchResult(0, outcome, reasons, missing)

    field_component = (
        _overlap(inputs.preferred_field_ids, inputs.scholarship_field_ids) * FIELD_WEIGHT
    )
    country_component = (
        _country_score(inputs.student_country, inputs.country) * COUNTRY_WEIGHT
    )
    funding_component = (
        _funding_score(inputs.funding_status, inputs.prefers_full_funding) * FUNDING_WEIGHT
    )
    academic_component = ACADEMIC_WEIGHT  # eligibility already encodes academic fit.

    score = round(
        field_component
        + country_component
        + funding_component
        + academic_component
    )

    if field_component == 0:
        reasons.append("No preferred academic field overlap.")
        missing.append("field_fit")
    if country_component == 0:
        reasons.append("Country is not a stated preference.")
    if funding_component == 0:
        reasons.append("Funding coverage does not match the preference.")

    if score >= MIN_MATCH_SCORE:
        reasons.insert(0, "Eligible and a strong profile match.")
        return MatchResult(score, "matched", reasons, missing)

    reasons.append("Eligible, but the profile match is weak.")
    return MatchResult(score, "not_selected", reasons, missing)


def rank(matches: list[tuple[int, MatchResult]]) -> list[tuple[int, MatchResult]]:
    """Rank by score descending, then by eligibility certainty."""
    return sorted(matches, key=lambda item: (item[1].score, item[0]), reverse=True)