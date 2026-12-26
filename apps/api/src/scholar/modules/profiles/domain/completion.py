"""Pure profile completion and readiness rules."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SectionCompletion:
    """Completion status for one profile section."""

    name: str
    required: bool
    complete: bool
    percentage: int
    missing_fields: tuple[str, ...]


@dataclass(frozen=True)
class ProfileCompletionResult:
    """Overall profile completion and readiness."""

    overall_percentage: int
    ready_for_discovery: bool
    sections: tuple[SectionCompletion, ...]


def calculate_completion(
    *,
    personal_missing: tuple[str, ...],
    academic_count: int,
    professional_count: int,
    language_count: int,
    document_count: int,
) -> ProfileCompletionResult:
    """Calculate completion from persisted profile counts."""
    personal_complete = not personal_missing
    personal_percentage = round((6 - len(personal_missing)) / 6 * 100)
    sections = (
        SectionCompletion(
            name="personal",
            required=True,
            complete=personal_complete,
            percentage=personal_percentage,
            missing_fields=personal_missing,
        ),
        SectionCompletion(
            name="academic",
            required=True,
            complete=academic_count > 0,
            percentage=100 if academic_count > 0 else 0,
            missing_fields=() if academic_count > 0 else ("academic_record",),
        ),
        SectionCompletion(
            name="professional",
            required=False,
            complete=professional_count > 0,
            percentage=100 if professional_count > 0 else 0,
            missing_fields=() if professional_count > 0 else ("experience_or_skill",),
        ),
        SectionCompletion(
            name="language",
            required=False,
            complete=language_count > 0,
            percentage=100 if language_count > 0 else 0,
            missing_fields=() if language_count > 0 else ("language_qualification",),
        ),
        SectionCompletion(
            name="documents",
            required=False,
            complete=document_count > 0,
            percentage=100 if document_count > 0 else 0,
            missing_fields=() if document_count > 0 else ("document",),
        ),
    )
    required = tuple(section for section in sections if section.required)
    overall = round(sum(section.percentage for section in sections) / len(sections))
    return ProfileCompletionResult(
        overall_percentage=overall,
        ready_for_discovery=all(section.complete for section in required),
        sections=sections,
    )
