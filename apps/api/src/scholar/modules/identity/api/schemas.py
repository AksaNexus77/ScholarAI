"""Authentication request and response schemas."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, EmailStr, SecretStr


class RegisterRequest(BaseModel):
    """Student registration request."""

    email: EmailStr
    password: SecretStr


class LoginRequest(BaseModel):
    """Password login request."""

    email: EmailStr
    password: SecretStr


class EmailRequest(BaseModel):
    """Public email action request."""

    email: EmailStr


class TokenRequest(BaseModel):
    """Public one-time token action request."""

    token: SecretStr


class PasswordResetConfirmRequest(BaseModel):
    """Password reset confirmation request."""

    token: SecretStr
    password: SecretStr


class ReauthRequest(BaseModel):
    """Fresh-sign-in request."""

    password: SecretStr


class DeleteAccountRequest(BaseModel):
    """Account deletion confirmation."""

    confirmation: str


class AuthUserResponse(BaseModel):
    """Current authenticated user."""

    id: uuid.UUID
    email: str
    status: str
    roles: tuple[str, ...]
    email_verified: bool


class AuthResponse(BaseModel):
    """Login or refresh response."""

    user: AuthUserResponse
    csrf_token: str


class RegisterResponse(BaseModel):
    """Registration response."""

    user: AuthUserResponse
    message: str


class SessionResponse(BaseModel):
    """Current session response."""

    user: AuthUserResponse
    csrf_token: str
    reauthenticated: bool


class MessageResponse(BaseModel):
    """A generic, non-sensitive response."""

    message: str
