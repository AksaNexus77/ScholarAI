"""Authentication use cases for the identity module."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from scholar.core.config import Settings
from scholar.core.errors import ProblemException
from scholar.modules.audit.public import record_audit_event
from scholar.modules.identity.domain.password_policy import (
    PasswordPolicyError,
    validate_password,
)
from scholar.modules.identity.infrastructure.email import EmailProvider
from scholar.modules.identity.infrastructure.models import User, UserSession
from scholar.modules.identity.infrastructure.passwords import PasswordHasher
from scholar.modules.identity.infrastructure.rate_limit import RateLimiter
from scholar.modules.identity.infrastructure.repository import IdentityRepository
from scholar.modules.identity.infrastructure.tokens import (
    constant_time_equal,
    csrf_token,
    generate_token,
    hash_token,
)

EMAIL_VERIFICATION_PURPOSE = "email_verification"
PASSWORD_RESET_PURPOSE = "password_reset"  # noqa: S105
REAUTH_WINDOW = timedelta(minutes=15)


@dataclass(frozen=True)
class AuthUser:
    """Authenticated user response."""

    id: uuid.UUID
    email: str
    status: str
    roles: tuple[str, ...]
    email_verified: bool


@dataclass(frozen=True)
class AuthResult:
    """Opaque access/refresh session tokens and user response."""

    access_token: str
    refresh_token: str
    csrf_token: str
    user: AuthUser


@dataclass(frozen=True)
class SessionContext:
    """Current authenticated session context."""

    session_id: uuid.UUID
    user: AuthUser
    csrf_token: str
    reauthenticated_at: datetime | None


@dataclass(frozen=True)
class RegistrationResult:
    """Registration response plus a delivery-only verification token."""

    user: AuthUser
    verification_token: str


@dataclass(frozen=True)
class EmailDelivery:
    """A one-time email delivery prepared after database commit."""

    recipient: str
    token: str
    purpose: str


class AuthService:
    """Coordinate identity persistence, hashing, sessions, and email."""

    def __init__(
        self,
        settings: Settings,
        repository: IdentityRepository,
        password_hasher: PasswordHasher,
        email_provider: EmailProvider,
        rate_limiter: RateLimiter,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._password_hasher = password_hasher
        self._email_provider = email_provider
        self._rate_limiter = rate_limiter

    def register(
        self,
        session: Session,
        *,
        email: str,
        password: str,
        ip_address: str,
    ) -> RegistrationResult:
        """Create a pending student account and verification token."""
        self._check_rate_limit(
            key=f"register:{ip_address}",
            limit=5,
            window_seconds=3600,
        )
        normalized_email = email.strip().lower()
        try:
            validate_password(password)
        except PasswordPolicyError as exc:
            raise ProblemException(
                422,
                "password_policy",
                str(exc),
            ) from None

        password_hash = self._password_hasher.hash(password)
        try:
            user_id = self._repository.register(session, normalized_email, password_hash)
        except IntegrityError:
            raise ProblemException(
                409,
                "email_taken",
                "An account with this email already exists.",
            ) from None

        verification_token = generate_token()
        self._repository.create_one_time_token(
            session,
            user_id=user_id,
            purpose=EMAIL_VERIFICATION_PURPOSE,
            token_hash=hash_token(
                verification_token,
                self._settings.session_pepper.get_secret_value(),
            ),
            expires_at=datetime.now(tz=UTC) + self._settings.email_verification_ttl,
        )
        record_audit_event(
            session,
            actor_id=user_id,
            actor_type="student",
            action="auth.registration_succeeded",
            entity_type="user",
            entity_id=user_id,
            metadata={"status": "pending_verification"},
        )
        user = self._repository.get_user(session, user_id)
        if user is None:
            raise LookupError("registered user not found")
        return RegistrationResult(
            user=self._user_response(session, user),
            verification_token=verification_token,
        )

    def request_verification(
        self,
        session: Session,
        *,
        email: str,
        ip_address: str,
    ) -> EmailDelivery | None:
        """Prepare verification email without revealing account existence."""
        self._check_rate_limit(
            key=f"verification:{ip_address}:{email}",
            limit=5,
            window_seconds=3600,
        )
        normalized_email = email.strip().lower()
        user_id = self._repository.lookup_user_id(session, normalized_email)
        if user_id is None:
            return None
        self._repository.bind_user(session, user_id)
        user = self._repository.get_user(session, user_id)
        if user is None or user.status != "pending_verification":
            return None
        token = generate_token()
        self._repository.create_one_time_token(
            session,
            user_id=user_id,
            purpose=EMAIL_VERIFICATION_PURPOSE,
            token_hash=hash_token(
                token,
                self._settings.session_pepper.get_secret_value(),
            ),
            expires_at=datetime.now(tz=UTC) + self._settings.email_verification_ttl,
        )
        return EmailDelivery(
            recipient=user.email,
            token=token,
            purpose=EMAIL_VERIFICATION_PURPOSE,
        )

    def confirm_verification(self, session: Session, token: str) -> AuthUser:
        """Consume a verification token and activate the account."""
        token_hash = hash_token(
            token,
            self._settings.session_pepper.get_secret_value(),
        )
        user_id = self._repository.lookup_one_time_token(
            session,
            purpose=EMAIL_VERIFICATION_PURPOSE,
            token_hash=token_hash,
        )
        if user_id is None:
            raise ProblemException(
                401,
                "invalid_or_expired_token",
                "The verification token is invalid or expired.",
            )
        self._repository.bind_user(session, user_id)
        self._repository.consume_one_time_token(
            session,
            user_id=user_id,
            purpose=EMAIL_VERIFICATION_PURPOSE,
            token_hash=token_hash,
        )
        user = self._repository.activate_user(session, user_id)
        record_audit_event(
            session,
            actor_id=user_id,
            actor_type="student",
            action="auth.email_verified",
            entity_type="user",
            entity_id=user_id,
            metadata={"status": "active"},
        )
        return self._user_response(session, user)

    def login(
        self,
        session: Session,
        *,
        email: str,
        password: str,
        ip_address: str,
    ) -> AuthResult:
        """Verify credentials and issue an opaque access/refresh session."""
        normalized_email = email.strip().lower()
        self._check_rate_limit(
            key=f"login:{ip_address}:{normalized_email}",
            limit=5,
            window_seconds=60,
        )
        identity = self._repository.login_identity(session, normalized_email)
        if identity is None or not self._password_hasher.verify(
            password,
            identity["password_hash"],
        ):
            record_audit_event(
                session,
                actor_id=None,
                actor_type="system",
                action="auth.login_failed",
                entity_type="user",
                entity_id=uuid.uuid5(uuid.NAMESPACE_DNS, normalized_email),
                metadata={"reason": "invalid_credentials"},
            )
            session.commit()
            raise ProblemException(
                401,
                "invalid_credentials",
                "Email or password is invalid.",
            )

        user_id = identity["user_id"]
        if identity["status"] == "disabled":
            raise ProblemException(
                403,
                "account_disabled",
                "This account is disabled.",
            )
        if identity["status"] != "active" or identity["email_verified_at"] is None:
            raise ProblemException(
                403,
                "email_not_verified",
                "Email verification is required before login.",
            )

        self._repository.bind_user(session, user_id)
        user = self._repository.get_user(session, user_id)
        if user is None:
            raise LookupError("user not found")
        if identity["password_hash"] is not None and self._password_hasher.needs_rehash(
            identity["password_hash"]
        ):
            self._repository.set_password(
                session,
                user_id,
                self._password_hasher.hash(password),
            )
        record_audit_event(
            session,
            actor_id=user_id,
            actor_type="student",
            action="auth.login_succeeded",
            entity_type="user",
            entity_id=user_id,
            metadata={"method": "password"},
        )
        return self._issue_session(session, user)

    def refresh(
        self,
        session: Session,
        *,
        refresh_token: str,
        csrf: str,
    ) -> AuthResult:
        """Rotate a live refresh token and issue a new access pair."""
        refresh_hash = hash_token(
            refresh_token,
            self._settings.session_pepper.get_secret_value(),
        )
        lookup = self._repository.lookup_refresh_session(session, refresh_hash)
        if lookup is None:
            raise ProblemException(
                401,
                "invalid_or_revoked_token",
                "The refresh token is invalid or revoked.",
            )
        self._repository.bind_user(session, lookup["user_id"])
        record = self._repository.get_session_by_id(session, lookup["session_id"])
        if record is None:
            raise ProblemException(
                401,
                "invalid_or_revoked_token",
                "The refresh token is invalid or revoked.",
            )
        self._require_csrf(record, csrf)
        if lookup["replay"]:
            self._repository.revoke_session(session, record.id)
            session.commit()
            raise ProblemException(
                401,
                "invalid_or_revoked_token",
                "The refresh token is invalid or revoked.",
            )

        user = self._repository.get_user(session, lookup["user_id"])
        if user is None:
            raise LookupError("user not found")
        now = datetime.now(tz=UTC)
        access_token = generate_token()
        new_refresh_token = generate_token()
        csrf = csrf_token(
            access_token,
            self._settings.csrf_secret.get_secret_value(),
        )
        self._repository.rotate_session(
            session,
            session_id=record.id,
            access_hash=hash_token(
                access_token,
                self._settings.session_pepper.get_secret_value(),
            ),
            refresh_hash=hash_token(
                new_refresh_token,
                self._settings.session_pepper.get_secret_value(),
            ),
            csrf_hash=hash_token(
                csrf,
                self._settings.session_pepper.get_secret_value(),
            ),
            access_expires_at=now + self._settings.auth_access_token_ttl,
            refresh_expires_at=now + self._settings.auth_refresh_token_ttl,
            idle_expires_at=now + self._settings.session_idle_ttl,
            previous_refresh_hash=refresh_hash,
        )
        return AuthResult(
            access_token=access_token,
            refresh_token=new_refresh_token,
            csrf_token=csrf,
            user=self._user_response(session, user),
        )

    def get_session(self, session: Session, access_token: str) -> SessionContext:
        """Resolve the current access token and return CSRF context."""
        record, user = self._resolve_access(session, access_token)
        csrf = csrf_token(
            access_token,
            self._settings.csrf_secret.get_secret_value(),
        )
        return SessionContext(
            session_id=record.id,
            user=self._user_response(session, user),
            csrf_token=csrf,
            reauthenticated_at=record.reauthenticated_at,
        )

    def reauth(
        self,
        session: Session,
        *,
        access_token: str,
        csrf: str,
        password: str,
    ) -> None:
        """Re-authenticate for a sensitive action."""
        record, user = self._resolve_access(session, access_token)
        self._require_csrf(record, csrf)
        if not self._password_hasher.verify(password, user.password_hash):
            raise ProblemException(
                401,
                "invalid_credentials",
                "Password is invalid.",
            )
        self._repository.mark_reauthenticated(session, record.id)
        record_audit_event(
            session,
            actor_id=user.id,
            actor_type="student",
            action="auth.reauthenticated",
            entity_type="user",
            entity_id=user.id,
            metadata={"method": "password"},
        )

    def logout(self, session: Session, *, access_token: str, csrf: str) -> None:
        """Revoke the current session."""
        record, user = self._resolve_access(session, access_token)
        self._require_csrf(record, csrf)
        self._repository.revoke_session(session, record.id)
        record_audit_event(
            session,
            actor_id=user.id,
            actor_type="student",
            action="auth.session_revoked",
            entity_type="session",
            entity_id=record.id,
            metadata={"reason": "logout"},
        )

    def request_password_reset(
        self,
        session: Session,
        *,
        email: str,
        ip_address: str,
    ) -> EmailDelivery | None:
        """Prepare a password reset without revealing account existence."""
        self._check_rate_limit(
            key=f"password-reset:{ip_address}:{email}",
            limit=5,
            window_seconds=3600,
        )
        normalized_email = email.strip().lower()
        user_id = self._repository.lookup_user_id(session, normalized_email)
        if user_id is None:
            return None
        self._repository.bind_user(session, user_id)
        user = self._repository.get_user(session, user_id)
        if user is None:
            return None
        token = generate_token()
        self._repository.create_one_time_token(
            session,
            user_id=user_id,
            purpose=PASSWORD_RESET_PURPOSE,
            token_hash=hash_token(
                token,
                self._settings.session_pepper.get_secret_value(),
            ),
            expires_at=datetime.now(tz=UTC) + self._settings.password_reset_ttl,
        )
        return EmailDelivery(
            recipient=user.email,
            token=token,
            purpose=PASSWORD_RESET_PURPOSE,
        )

    def confirm_password_reset(
        self,
        session: Session,
        *,
        token: str,
        password: str,
    ) -> None:
        """Consume a reset token, replace password, and revoke sessions."""
        try:
            validate_password(password)
        except PasswordPolicyError as exc:
            raise ProblemException(422, "password_policy", str(exc)) from None
        token_hash = hash_token(
            token,
            self._settings.session_pepper.get_secret_value(),
        )
        user_id = self._repository.lookup_one_time_token(
            session,
            purpose=PASSWORD_RESET_PURPOSE,
            token_hash=token_hash,
        )
        if user_id is None:
            raise ProblemException(
                401,
                "invalid_or_expired_token",
                "The reset token is invalid or expired.",
            )
        self._repository.bind_user(session, user_id)
        self._repository.consume_one_time_token(
            session,
            user_id=user_id,
            purpose=PASSWORD_RESET_PURPOSE,
            token_hash=token_hash,
        )
        self._repository.set_password(
            session,
            user_id,
            self._password_hasher.hash(password),
        )
        self._repository.revoke_all_sessions(session, user_id)
        record_audit_event(
            session,
            actor_id=user_id,
            actor_type="student",
            action="auth.password_reset",
            entity_type="user",
            entity_id=user_id,
            metadata={"sessions_revoked": True},
        )

    def delete_account(
        self,
        session: Session,
        *,
        access_token: str,
        csrf: str,
        confirmation: str,
    ) -> None:
        """Delete the current account after fresh sign-in and confirmation."""
        record, user = self._resolve_access(session, access_token)
        self._require_csrf(record, csrf)
        if confirmation.strip().casefold() != "delete":
            raise ProblemException(
                422,
                "confirmation_required",
                "Type DELETE to confirm account deletion.",
            )
        if (
            record.reauthenticated_at is None
            or datetime.now(tz=UTC) - record.reauthenticated_at > REAUTH_WINDOW
        ):
            raise ProblemException(
                403,
                "reauthentication_required",
                "Fresh sign-in is required for account deletion.",
            )
        record_audit_event(
            session,
            actor_id=None,
            actor_type="system",
            action="auth.account_deleted",
            entity_type="user",
            entity_id=user.id,
            metadata={"reason": "student_request"},
        )
        self._repository.delete_user(session, user.id)

    def deliver_verification(self, delivery: EmailDelivery) -> None:
        """Send a prepared verification email after commit."""
        link = f"{self._settings.scholar_base_url}/verify-email?token={delivery.token}"
        self._email_provider.send_verification(
            recipient=delivery.recipient,
            link=link,
        )

    def deliver_password_reset(self, delivery: EmailDelivery) -> None:
        """Send a prepared password-reset email after commit."""
        link = f"{self._settings.scholar_base_url}/reset-password?token={delivery.token}"
        self._email_provider.send_password_reset(
            recipient=delivery.recipient,
            link=link,
        )

    def _issue_session(self, session: Session, user: User) -> AuthResult:
        now = datetime.now(tz=UTC)
        access_token = generate_token()
        refresh_token = generate_token()
        csrf = csrf_token(
            access_token,
            self._settings.csrf_secret.get_secret_value(),
        )
        pepper = self._settings.session_pepper.get_secret_value()
        self._repository.create_session(
            session,
            user_id=user.id,
            access_hash=hash_token(access_token, pepper),
            refresh_hash=hash_token(refresh_token, pepper),
            csrf_hash=hash_token(csrf, pepper),
            access_expires_at=now + self._settings.auth_access_token_ttl,
            refresh_expires_at=now + self._settings.auth_refresh_token_ttl,
            idle_expires_at=now + self._settings.session_idle_ttl,
            absolute_expires_at=now + self._settings.auth_refresh_token_ttl,
        )
        return AuthResult(
            access_token=access_token,
            refresh_token=refresh_token,
            csrf_token=csrf,
            user=self._user_response(session, user),
        )

    def _resolve_access(
        self,
        session: Session,
        access_token: str,
    ) -> tuple[UserSession, User]:
        access_hash = hash_token(
            access_token,
            self._settings.session_pepper.get_secret_value(),
        )
        user_id = self._repository.lookup_access_session(session, access_hash)
        if user_id is None:
            raise ProblemException(
                401,
                "invalid_or_revoked_token",
                "The session is invalid or revoked.",
            )
        self._repository.bind_user(session, user_id)
        record = self._repository.get_session_by_access_hash(session, access_hash)
        user = self._repository.get_user(session, user_id)
        if record is None or user is None:
            raise ProblemException(
                401,
                "invalid_or_revoked_token",
                "The session is invalid or revoked.",
            )
        return record, user

    def _require_csrf(self, record: UserSession, csrf: str) -> None:
        if record.csrf_token_hash is None:
            raise ProblemException(
                403,
                "csrf_invalid",
                "The CSRF token is invalid.",
            )
        candidate = hash_token(
            csrf,
            self._settings.session_pepper.get_secret_value(),
        )
        if not constant_time_equal(candidate, record.csrf_token_hash):
            raise ProblemException(
                403,
                "csrf_invalid",
                "The CSRF token is invalid.",
            )

    def _user_response(self, session: Session, user: User) -> AuthUser:
        roles = tuple(self._repository.get_roles(session, user.id))
        return AuthUser(
            id=user.id,
            email=user.email,
            status=user.status,
            roles=roles,
            email_verified=user.email_verified_at is not None,
        )

    def _check_rate_limit(
        self,
        *,
        key: str,
        limit: int,
        window_seconds: int,
    ) -> None:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        if not self._rate_limiter.allow(
            key=f"auth:{digest}",
            limit=limit,
            window_seconds=window_seconds,
        ):
            raise ProblemException(
                429,
                "rate_limited",
                "Too many authentication attempts. Try again later.",
            )
