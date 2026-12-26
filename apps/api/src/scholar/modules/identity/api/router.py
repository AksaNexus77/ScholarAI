"""Authentication HTTP routes."""

from __future__ import annotations

from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.core.errors import ProblemException
from scholar.modules.identity.api.schemas import (
    AuthResponse,
    AuthUserResponse,
    DeleteAccountRequest,
    EmailRequest,
    LoginRequest,
    MessageResponse,
    PasswordResetConfirmRequest,
    ReauthRequest,
    RegisterRequest,
    RegisterResponse,
    SessionResponse,
    TokenRequest,
)
from scholar.modules.identity.application.service import (
    AuthResult,
    AuthService,
    AuthUser,
    EmailDelivery,
)

router = APIRouter()
ACCESS_COOKIE = "scholar_session"
REFRESH_COOKIE = "scholar_refresh"
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]


def _auth_service(request: Request) -> AuthService:
    return cast(AuthService, request.app.state.auth_service)


def _ip_address(request: Request) -> str:
    return request.client.host if request.client is not None else "unknown"


def _user_response(user: AuthUser) -> AuthUserResponse:
    return AuthUserResponse(
        id=user.id,
        email=user.email,
        status=user.status,
        roles=user.roles,
        email_verified=user.email_verified,
    )


def _set_auth_cookies(
    response: Response,
    result: AuthResult,
    *,
    secure: bool,
    access_max_age: int,
    refresh_max_age: int,
) -> None:
    response.set_cookie(
        ACCESS_COOKIE,
        result.access_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
        max_age=access_max_age,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        result.refresh_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
        max_age=refresh_max_age,
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/")


@router.post("/register", status_code=201)
async def register(
    request: Request,
    payload: RegisterRequest,
    session: DB_SESSION_DEP,
) -> RegisterResponse:
    auth = _auth_service(request)
    result = auth.register(
        session,
        email=str(payload.email),
        password=payload.password.get_secret_value(),
        ip_address=_ip_address(request),
    )
    session.commit()
    auth.deliver_verification(
        EmailDelivery(
            recipient=result.user.email,
            token=result.verification_token,
            purpose="email_verification",
        )
    )
    return RegisterResponse(
        user=_user_response(result.user),
        message="Verification email sent.",
    )


@router.post("/email-verifications", status_code=202)
async def request_email_verification(
    request: Request,
    payload: EmailRequest,
    session: DB_SESSION_DEP,
) -> MessageResponse:
    auth = _auth_service(request)
    delivery = auth.request_verification(
        session,
        email=str(payload.email),
        ip_address=_ip_address(request),
    )
    session.commit()
    if delivery is not None:
        auth.deliver_verification(delivery)
    return MessageResponse(message="If the account exists, a verification email was sent.")


@router.post("/email-verifications/confirm")
async def confirm_email_verification(
    request: Request,
    payload: TokenRequest,
    session: DB_SESSION_DEP,
) -> AuthUserResponse:
    auth = _auth_service(request)
    user = auth.confirm_verification(
        session,
        payload.token.get_secret_value(),
    )
    session.commit()
    return _user_response(user)


@router.post("/login")
async def login(
    request: Request,
    payload: LoginRequest,
    session: DB_SESSION_DEP,
) -> Response:
    auth = _auth_service(request)
    result = auth.login(
        session,
        email=str(payload.email),
        password=payload.password.get_secret_value(),
        ip_address=_ip_address(request),
    )
    session.commit()
    response = AuthResponse(
        user=_user_response(result.user),
        csrf_token=result.csrf_token,
    )
    response_obj = Response(
        content=response.model_dump_json(),
        media_type="application/json",
    )
    _set_auth_cookies(
        response_obj,
        result,
        secure=request.app.state.settings.is_production,
        access_max_age=int(request.app.state.settings.auth_access_token_ttl.total_seconds()),
        refresh_max_age=int(request.app.state.settings.auth_refresh_token_ttl.total_seconds()),
    )
    return response_obj


@router.post("/refresh")
async def refresh(
    request: Request,
    session: DB_SESSION_DEP,
) -> Response:
    refresh_token = request.cookies.get(REFRESH_COOKIE)
    csrf = request.headers.get("X-CSRF-Token")
    if refresh_token is None or csrf is None:
        raise ProblemException(
            401,
            "invalid_or_revoked_token",
            "Refresh token and CSRF token are required.",
        )
    auth = _auth_service(request)
    result = auth.refresh(session, refresh_token=refresh_token, csrf=csrf)
    session.commit()
    response = AuthResponse(
        user=_user_response(result.user),
        csrf_token=result.csrf_token,
    )
    response_obj = Response(
        content=response.model_dump_json(),
        media_type="application/json",
    )
    _set_auth_cookies(
        response_obj,
        result,
        secure=request.app.state.settings.is_production,
        access_max_age=int(request.app.state.settings.auth_access_token_ttl.total_seconds()),
        refresh_max_age=int(request.app.state.settings.auth_refresh_token_ttl.total_seconds()),
    )
    return response_obj


@router.get("/session")
async def current_session(
    request: Request,
    session: DB_SESSION_DEP,
) -> SessionResponse:
    access_token = request.cookies.get(ACCESS_COOKIE)
    if access_token is None:
        raise ProblemException(
            401,
            "invalid_or_revoked_token",
            "A session is required.",
        )
    context = _auth_service(request).get_session(session, access_token)
    return SessionResponse(
        user=_user_response(context.user),
        csrf_token=context.csrf_token,
        reauthenticated=context.reauthenticated_at is not None,
    )


@router.post("/reauth")
async def reauth(
    request: Request,
    payload: ReauthRequest,
    session: DB_SESSION_DEP,
) -> MessageResponse:
    access_token = request.cookies.get(ACCESS_COOKIE)
    csrf = request.headers.get("X-CSRF-Token")
    if access_token is None or csrf is None:
        raise ProblemException(
            401,
            "invalid_or_revoked_token",
            "A session and CSRF token are required.",
        )
    _auth_service(request).reauth(
        session,
        access_token=access_token,
        csrf=csrf,
        password=payload.password.get_secret_value(),
    )
    session.commit()
    return MessageResponse(message="Fresh sign-in confirmed.")


@router.post("/logout")
async def logout(
    request: Request,
    session: DB_SESSION_DEP,
) -> Response:
    access_token = request.cookies.get(ACCESS_COOKIE)
    csrf = request.headers.get("X-CSRF-Token")
    if access_token is None or csrf is None:
        raise ProblemException(
            401,
            "invalid_or_revoked_token",
            "A session and CSRF token are required.",
        )
    _auth_service(request).logout(session, access_token=access_token, csrf=csrf)
    session.commit()
    response = MessageResponse(message="Signed out.")
    response_obj = Response(content=response.model_dump_json(), media_type="application/json")
    _clear_auth_cookies(response_obj)
    return response_obj


@router.post("/password-resets", status_code=202)
async def request_password_reset(
    request: Request,
    payload: EmailRequest,
    session: DB_SESSION_DEP,
) -> MessageResponse:
    auth = _auth_service(request)
    delivery = auth.request_password_reset(
        session,
        email=str(payload.email),
        ip_address=_ip_address(request),
    )
    session.commit()
    if delivery is not None:
        auth.deliver_password_reset(delivery)
    return MessageResponse(message="If the account exists, a reset email was sent.")


@router.post("/password-resets/confirm")
async def confirm_password_reset(
    request: Request,
    payload: PasswordResetConfirmRequest,
    session: DB_SESSION_DEP,
) -> MessageResponse:
    _auth_service(request).confirm_password_reset(
        session,
        token=payload.token.get_secret_value(),
        password=payload.password.get_secret_value(),
    )
    session.commit()
    return MessageResponse(message="Password updated.")


@router.delete("/account")
async def delete_account(
    request: Request,
    payload: DeleteAccountRequest,
    session: DB_SESSION_DEP,
) -> Response:
    access_token = request.cookies.get(ACCESS_COOKIE)
    csrf = request.headers.get("X-CSRF-Token")
    if access_token is None or csrf is None:
        raise ProblemException(
            401,
            "invalid_or_revoked_token",
            "A session and CSRF token are required.",
        )
    _auth_service(request).delete_account(
        session,
        access_token=access_token,
        csrf=csrf,
        confirmation=payload.confirmation,
    )
    session.commit()
    response = MessageResponse(message="Account deleted.")
    response_obj = Response(content=response.model_dump_json(), media_type="application/json")
    _clear_auth_cookies(response_obj)
    return response_obj
