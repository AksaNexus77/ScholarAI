"""Public identity interface for authenticated cross-module use."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.core.errors import ProblemException
from scholar.modules.identity.application.service import AuthService

DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]


@dataclass(frozen=True)
class CurrentUser:
    """Authenticated user context exposed to other modules."""

    id: uuid.UUID
    email: str
    roles: tuple[str, ...]


def _auth_service(request: Request) -> AuthService:
    return cast(AuthService, request.app.state.auth_service)


def get_current_user(
    request: Request,
    session: DB_SESSION_DEP,
) -> CurrentUser:
    """Resolve the current browser session and enforce student access."""
    access_token = request.cookies.get("scholar_session")
    if access_token is None:
        raise ProblemException(
            401,
            "invalid_or_revoked_token",
            "A session is required.",
        )
    context = _auth_service(request).get_session(session, access_token)
    if "student" not in context.user.roles:
        raise ProblemException(
            403,
            "forbidden_role",
            "A student session is required.",
        )
    return CurrentUser(
        id=context.user.id,
        email=context.user.email,
        roles=context.user.roles,
    )


def get_current_account(
    request: Request,
    session: DB_SESSION_DEP,
) -> CurrentUser:
    """Resolve any authenticated account regardless of role (for admin routes)."""
    access_token = request.cookies.get("scholar_session")
    if access_token is None:
        raise ProblemException(
            401,
            "invalid_or_revoked_token",
            "A session is required.",
        )
    context = _auth_service(request).get_session(session, access_token)
    return CurrentUser(
        id=context.user.id,
        email=context.user.email,
        roles=context.user.roles,
    )


ACCOUNT_DEP = Annotated[CurrentUser, Depends(get_current_account)]


def require_admin(user: ACCOUNT_DEP) -> CurrentUser:
    """Allow only accounts holding the admin role."""
    if "admin" not in user.roles:
        raise ProblemException(
            403,
            "forbidden_role",
            "An admin session is required.",
        )
    return user


ADMIN_DEP = Annotated[CurrentUser, Depends(require_admin)]


def require_csrf(
    request: Request,
    session: DB_SESSION_DEP,
) -> None:
    """Validate the browser CSRF token for a state-changing request."""
    access_token = request.cookies.get("scholar_session")
    csrf = request.headers.get("X-CSRF-Token")
    if access_token is None or csrf is None:
        raise ProblemException(
            401,
            "invalid_or_revoked_token",
            "A session and CSRF token are required.",
        )
    context = _auth_service(request).get_session(session, access_token)
    if csrf != context.csrf_token:
        raise ProblemException(
            403,
            "csrf_invalid",
            "The CSRF token is invalid.",
        )
