"""Application preparation domain (Model 16).

Deterministic helpers that build a checklist, map required documents, compute
progress, and draft text strictly from the student's genuine stored data.
Nothing here invents achievements, scores, recommendations, or declarations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Origin = Literal["profile", "ai_draft", "student_edited", "system"]


@dataclass(frozen=True)
class Requirement:
    kind: str
    rule: dict[str, object]


@dataclass(frozen=True)
class StudentFacts:
    name: str | None = None
    degree_level: str | None = None
    fields: list[str] = field(default_factory=list)
    gpa: float | None = None
    gpa_scale: float | None = None
    language_tests: list[dict[str, object]] = field(default_factory=list)
    document_types: list[str] = field(default_factory=list)
    experiences: list[dict[str, object]] = field(default_factory=list)


@dataclass(frozen=True)
class ChecklistItem:
    key: str
    label: str
    satisfied: bool
    missing: str | None = None


@dataclass(frozen=True)
class Draft:
    key: str
    label: str
    text: str
    origin: Origin


def build_checklist(
    requirements: list[Requirement],
    facts: StudentFacts,
) -> list[ChecklistItem]:
    """Derive a checklist from requirements and the student's genuine facts."""
    items: list[ChecklistItem] = []
    for requirement in requirements:
        kind = requirement.kind
        rule = requirement.rule
        if kind == "documents":
            raw_required = rule.get("require")
            required = [
                canonical
                for d in (raw_required if isinstance(raw_required, list) else [])
                if (canonical := _canonical_document(d)) is not None
            ]
            if not required:
                items.append(ChecklistItem("documents", "Required documents", True))
                continue
            provided = {
                canonical
                for d in facts.document_types
                if (canonical := _canonical_document(d)) is not None
            }
            missing = [doc for doc in required if doc not in provided]
            items.append(
                ChecklistItem(
                    "documents",
                    "Required documents",
                    not missing,
                    None if not missing else "missing: " + ", ".join(missing),
                )
            )
        elif kind == "language":
            test = rule.get("test")
            if test is None:
                items.append(ChecklistItem("language", "Language requirement", True))
                continue
            satisfied = any(t.get("test") == test for t in facts.language_tests)
            items.append(
                ChecklistItem(
                    "language",
                    f"Language test ({test})",
                    satisfied,
                    None if satisfied else f"no {test} qualification on file",
                )
            )
        elif kind == "eligibility":
            minimum = _as_float(rule.get("min_gpa"))
            if minimum is None:
                items.append(ChecklistItem("eligibility", "Eligibility information", True))
                continue
            if facts.gpa is None or facts.gpa_scale is None:
                items.append(
                    ChecklistItem("eligibility", "Eligibility information", False, "gpa missing")
                )
            else:
                normalized = facts.gpa / facts.gpa_scale * 100
                items.append(
                    ChecklistItem(
                        "eligibility",
                        "Eligibility information",
                        normalized >= minimum,
                        None if normalized >= minimum else f"GPA {normalized:.1f} below {minimum}",
                    )
                )
        else:
            items.append(ChecklistItem(kind, f"{kind} requirement", True))
    return items


_DOCUMENT_CATEGORIES = {
    "academic_document",
    "degree_certificate",
    "transcript",
    "enrollment_certificate",
    "language_certificate",
    "passport_identity",
    "cv_resume",
    "motivation_letter",
    "statement_of_purpose",
    "recommendation_letter",
    "research_paper",
    "research_proposal",
    "publication",
    "award_honor",
    "internship_employment_certificate",
    "other_supporting_document",
}

_DOCUMENT_ALIASES = {
    "id": "passport_identity",
    "passport": "passport_identity",
    "language_score": "language_certificate",
    "cv": "cv_resume",
    "recommendation": "recommendation_letter",
    "other": "other_supporting_document",
}


def _canonical_document(value: object) -> str | None:
    key = _DOCUMENT_ALIASES.get(str(value), str(value))
    return key if key in _DOCUMENT_CATEGORIES else None


def progress(items: list[ChecklistItem]) -> tuple[int, int]:
    """Return (satisfied, total) for a checklist."""
    if not items:
        return 0, 0
    satisfied = sum(1 for item in items if item.satisfied)
    return satisfied, len(items)


def draft_from_facts(facts: StudentFacts, *, kind: str) -> Draft:
    """Draft a text using ONLY genuine student facts.

    The text is a structured summary of stored data. It never adds achievements,
    scores, recommendations, or declarations that are not in the profile.
    """
    parts: list[str] = []
    if facts.name:
        parts.append(f"Name: {facts.name}.")
    if facts.degree_level:
        parts.append(f"Degree level: {facts.degree_level}.")
    if facts.fields:
        parts.append("Fields: " + ", ".join(facts.fields) + ".")
    if facts.gpa is not None and facts.gpa_scale is not None:
        parts.append(f"GPA: {facts.gpa}/{facts.gpa_scale}.")
    if facts.language_tests:
        parts.append(
            "Languages: "
            + "; ".join(f"{test.get('test')} {test.get('score')}" for test in facts.language_tests)
            + "."
        )
    if facts.experiences:
        parts.append(f"Experiences on file: {len(facts.experiences)}.")
    if not parts:
        parts.append("No student information is available yet.")

    if kind == "motivation_letter":
        header = "Draft motivation letter (auto-generated from profile)."
    elif kind == "statement_of_purpose":
        header = "Draft statement of purpose (auto-generated from profile)."
    else:
        header = f"Draft {kind.replace('_', ' ')} (auto-generated from profile)."
    # Explicit reminder that the student must review and is responsible for content.
    footer = (
        " Review required: this draft contains only information stored in your profile. "
        "Do not submit until you have reviewed it and confirmed it is accurate."
    )
    text = f"{header}\n" + "\n".join(parts) + footer
    return Draft(key=kind, label=kind.replace("_", " "), text=text, origin="ai_draft")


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
