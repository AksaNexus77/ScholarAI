"""Pure academic-field hierarchy rules."""

from __future__ import annotations

FIELD_LEVELS = (
    "category",
    "discipline",
    "specialization",
    "sub_specialization",
)


def parent_level(level: str) -> str | None:
    """Return the required parent level for a taxonomy level."""
    try:
        index = FIELD_LEVELS.index(level)
    except ValueError:
        return None
    if index == 0:
        return None
    return FIELD_LEVELS[index - 1]
