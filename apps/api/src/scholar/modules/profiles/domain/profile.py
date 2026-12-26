"""Pure profile completion rules."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ProfileCompletion:
    """Derived profile completion metadata."""

    percentage: int
    complete: bool
    missing_fields: tuple[str, ...]
    optional_missing_fields: tuple[str, ...]


def profile_completion(
    *,
    name: str | None,
    nationality: str | None,
    country: str | None,
    contact: dict[str, object] | None,
    dob: object | None,
    address: str | None,
    educational_goals: str | None,
) -> ProfileCompletion:
    """Calculate completion from persisted profile values."""
    required = {
        "name": name,
        "nationality": nationality,
        "country": country,
        "contact": contact,
        "dob": dob,
        "address": address,
    }
    missing = tuple(name for name, value in required.items() if not value)
    optional_missing = ("educational_goals",) if not educational_goals else ()
    percentage = round((len(required) - len(missing)) / len(required) * 100)
    return ProfileCompletion(
        percentage=percentage,
        complete=not missing,
        missing_fields=missing,
        optional_missing_fields=optional_missing,
    )
