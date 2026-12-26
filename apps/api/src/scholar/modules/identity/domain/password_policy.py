"""Pure password policy checks for account authentication."""

from __future__ import annotations

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128
COMMON_PASSWORDS = frozenset(
    {
        "password",
        "password123",
        "123456789012",
        "qwertyuiop12",
        "letmein12345",
        "changeme1234",
    }
)


class PasswordPolicyError(ValueError):
    """Raised when a password violates the account password policy."""


def validate_password(password: str) -> None:
    """Reject short, oversized, or common passwords."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordPolicyError("Password must contain at least 12 characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise PasswordPolicyError("Password must not exceed 128 characters.")
    if password.casefold() in COMMON_PASSWORDS:
        raise PasswordPolicyError("Password is too common.")
