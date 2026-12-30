"""Application approval and submission state machine (Model 17).

Hard rules:
* A submission requires an explicit, unconsumed, unexpired approval bound to
  the exact immutable version (by id and hash).
* Material changes (a new version) void any prior approval.
* Legal declarations are made by the student; the platform never fabricates a
  declaration or proof of submission.
* Without a real confirmation adapter the result is ``unconfirmed``; the
  platform never claims a submission succeeded that it did not verify.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ApplicationStatus = Literal[
    "discovered",
    "verified",
    "matched",
    "preparing",
    "missing_information",
    "ready_for_review",
    "awaiting_approval",
    "submitted",
    "submission_unconfirmed",
    "under_review",
    "accepted",
    "rejected",
]

# Allowed forward transitions. Submit is gated separately by an approval.
TRANSITIONS: dict[ApplicationStatus, set[ApplicationStatus]] = {
    "discovered": {"verified", "matched", "preparing", "missing_information"},
    "verified": {"matched", "preparing", "missing_information"},
    "matched": {"preparing", "missing_information"},
    "preparing": {"missing_information", "ready_for_review"},
    "missing_information": {"preparing", "ready_for_review"},
    "ready_for_review": {"awaiting_approval", "missing_information"},
    "awaiting_approval": {"submitted", "submission_unconfirmed", "ready_for_review", "rejected"},
    "submitted": {"under_review", "accepted", "rejected"},
    "submission_unconfirmed": {"ready_for_review", "under_review", "rejected"},
    "under_review": {"accepted", "rejected"},
    "accepted": set(),
    "rejected": set(),
}


class TransitionError(ValueError):
    """Raised when a status transition is not allowed."""


def can_transition(current: ApplicationStatus, target: ApplicationStatus) -> bool:
    """Return True if the transition is permitted by the state machine."""
    return target in TRANSITIONS.get(current, set())


def transition(current: ApplicationStatus, target: ApplicationStatus) -> ApplicationStatus:
    """Validate and return the new status, raising on an illegal transition."""
    if not can_transition(current, target):
        raise TransitionError(f"illegal transition: {current} -> {target}")
    return target


@dataclass(frozen=True)
class ApprovalContext:
    """The approval required to submit a specific version."""

    version_id: str
    version_hash: str
    approval_id: str
    consumed: bool
    expired: bool
