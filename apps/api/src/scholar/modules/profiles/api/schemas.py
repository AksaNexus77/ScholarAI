"""Student profile request and response schemas."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, EmailStr, field_validator, model_validator


class ContactInfo(BaseModel):
    """Student contact information."""

    email: EmailStr | None = None
    phone: str | None = None
    preferred_method: Literal["email", "phone"] | None = None

    @model_validator(mode="after")
    def _validate_any_contact(self) -> ContactInfo:
        if self.email is None and self.phone is None:
            raise ValueError("Contact information must include email or phone.")
        return self


class PrivacySettings(BaseModel):
    """Student-controlled profile privacy settings."""

    profile_visible: bool = True
    show_contact: bool = False
    show_dob: bool = False
    show_nationality: bool = True


class ProfilePayload(BaseModel):
    """Editable profile fields."""

    name: str | None = None
    nationality: str | None = None
    country: str | None = None
    contact: ContactInfo | None = None
    dob: date | None = None
    address: str | None = None
    educational_goals: str | None = None
    privacy_settings: PrivacySettings | None = None

    @field_validator("name", "nationality", "country", "address", "educational_goals")
    @classmethod
    def _validate_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Text fields must not be blank.")
        return normalized


class ProfileCompletionResponse(BaseModel):
    """Derived profile completion metadata."""

    percentage: int
    complete: bool
    missing_fields: tuple[str, ...]
    optional_missing_fields: tuple[str, ...]


class ProfileResponse(BaseModel):
    """Persisted student profile."""

    id: uuid.UUID
    user_id: uuid.UUID
    name: str | None
    nationality: str | None
    country: str | None
    contact: ContactInfo | None
    dob: date | None
    address: str | None
    educational_goals: str | None
    privacy_settings: PrivacySettings
    completion: ProfileCompletionResponse


class MessageResponse(BaseModel):
    """A profile operation response."""

    message: str
