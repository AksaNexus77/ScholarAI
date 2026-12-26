"""Authentication domain, service, and token tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from scholar.core.config import Settings
from scholar.core.errors import ProblemException
from scholar.modules.identity.application.service import AuthService
from scholar.modules.identity.domain.password_policy import (
    PasswordPolicyError,
    validate_password,
)
from scholar.modules.identity.infrastructure.models import User, UserSession
from scholar.modules.identity.infrastructure.repository import (
    IdentityRepository,
    LoginIdentity,
    RefreshLookup,
)
from scholar.modules.identity.infrastructure.tokens import (
    constant_time_equal,
    csrf_token,
    generate_token,
    hash_token,
)


class FakePasswordHasher:
    def hash(self, password: str) -> str:
        return f"argon2:{password}"

    def verify(self, password: str, password_hash: str | None) -> bool:
        return password_hash == f"argon2:{password}"

    def needs_rehash(self, password_hash: str) -> bool:
        return False


class FakeEmailProvider:
    def __init__(self) -> None:
        self.verification: tuple[str, str] | None = None
        self.reset: tuple[str, str] | None = None

    def send_verification(self, *, recipient: str, link: str) -> None:
        self.verification = (recipient, link)

    def send_password_reset(self, *, recipient: str, link: str) -> None:
        self.reset = (recipient, link)


class FakeRateLimiter:
    def __init__(self, allow: bool = True) -> None:
        self.allow_value = allow

    def allow(self, *, key: str, limit: int, window_seconds: int) -> bool:
        return self.allow_value


class FakeRepository(IdentityRepository):
    def __init__(self, user: User) -> None:
        self.user = user
        self.session_record: UserSession | None = None
        self.login_identity_value: LoginIdentity | None = None
        self.refresh_lookup: RefreshLookup | None = None
        self.created_tokens: list[tuple[str, str, datetime]] = []
        self.revoked: list[uuid.UUID] = []
        self.reauthenticated: list[uuid.UUID] = []
        self.deleted = False
        self.password_hash: str | None = user.password_hash

    def register(self, session: Session, email: str, password_hash: str) -> uuid.UUID:
        self.user.email = email
        self.user.password_hash = password_hash
        return self.user.id

    def login_identity(self, session: Session, email: str) -> LoginIdentity | None:
        return self.login_identity_value

    def lookup_user_id(self, session: Session, email: str) -> uuid.UUID | None:
        return self.user.id

    def lookup_access_session(self, session: Session, access_token_hash: str) -> uuid.UUID | None:
        return self.user.id

    def lookup_refresh_session(
        self, session: Session, refresh_token_hash: str
    ) -> RefreshLookup | None:
        return self.refresh_lookup

    def lookup_one_time_token(
        self,
        session: Session,
        *,
        purpose: str,
        token_hash: str,
    ) -> uuid.UUID | None:
        return self.user.id

    def bind_user(self, session: Session, user_id: uuid.UUID) -> None:
        return None

    def get_user(self, session: Session, user_id: uuid.UUID) -> User | None:
        return self.user

    def get_roles(self, session: Session, user_id: uuid.UUID) -> list[str]:
        return ["student"]

    def create_session(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        access_hash: str,
        refresh_hash: str,
        csrf_hash: str,
        access_expires_at: datetime,
        refresh_expires_at: datetime,
        idle_expires_at: datetime,
        absolute_expires_at: datetime,
    ) -> UserSession:
        record = UserSession(
            user_id=user_id,
            token_hash=access_hash,
            expires_at=access_expires_at,
            refresh_token_hash=refresh_hash,
            csrf_token_hash=csrf_hash,
            refresh_expires_at=refresh_expires_at,
            idle_expires_at=idle_expires_at,
            absolute_expires_at=absolute_expires_at,
        )
        self.session_record = record
        return record

    def get_session_by_access_hash(self, session: Session, access_hash: str) -> UserSession | None:
        return self.session_record

    def get_session_by_id(self, session: Session, session_id: uuid.UUID) -> UserSession | None:
        return self.session_record

    def rotate_session(
        self,
        session: Session,
        *,
        session_id: uuid.UUID,
        access_hash: str,
        refresh_hash: str,
        csrf_hash: str,
        access_expires_at: datetime,
        refresh_expires_at: datetime,
        idle_expires_at: datetime,
        previous_refresh_hash: str,
    ) -> UserSession:
        assert self.session_record is not None
        self.session_record.token_hash = access_hash
        self.session_record.refresh_token_hash = refresh_hash
        self.session_record.csrf_token_hash = csrf_hash
        self.session_record.expires_at = access_expires_at
        self.session_record.refresh_expires_at = refresh_expires_at
        self.session_record.idle_expires_at = idle_expires_at
        self.session_record.previous_refresh_hash = previous_refresh_hash
        return self.session_record

    def revoke_session(self, session: Session, session_id: uuid.UUID) -> None:
        self.revoked.append(session_id)

    def revoke_all_sessions(self, session: Session, user_id: uuid.UUID) -> None:
        self.revoked.append(user_id)

    def mark_reauthenticated(self, session: Session, session_id: uuid.UUID) -> None:
        self.reauthenticated.append(session_id)

    def create_one_time_token(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        purpose: str,
        token_hash: str,
        expires_at: datetime,
    ) -> Any:
        self.created_tokens.append((purpose, token_hash, expires_at))
        return object()

    def consume_one_time_token(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        purpose: str,
        token_hash: str,
    ) -> Any:
        return object()

    def activate_user(self, session: Session, user_id: uuid.UUID) -> User:
        self.user.status = "active"
        self.user.email_verified_at = datetime.now(tz=UTC)
        return self.user

    def set_password(self, session: Session, user_id: uuid.UUID, password_hash: str) -> User:
        self.password_hash = password_hash
        self.user.password_hash = password_hash
        return self.user

    def delete_user(self, session: Session, user_id: uuid.UUID) -> None:
        self.deleted = True


def _service(
    settings: Settings,
    repository: FakeRepository,
) -> tuple[AuthService, FakeEmailProvider, FakeRateLimiter]:
    email = FakeEmailProvider()
    limiter = FakeRateLimiter()
    return (
        AuthService(
            settings,
            repository,
            FakePasswordHasher(),
            email,
            limiter,
        ),
        email,
        limiter,
    )


def _session_record(
    settings: Settings,
    repository: FakeRepository,
    *,
    access_token: str,
    csrf: str,
) -> UserSession:
    now = datetime.now(tz=UTC)
    record = UserSession(
        user_id=repository.user.id,
        token_hash=hash_token(
            access_token,
            settings.session_pepper.get_secret_value(),
        ),
        expires_at=now + timedelta(minutes=15),
        refresh_token_hash="refresh",  # noqa: S106
        csrf_token_hash=hash_token(
            csrf,
            settings.session_pepper.get_secret_value(),
        ),
        refresh_expires_at=now + timedelta(days=30),
        idle_expires_at=now + timedelta(hours=12),
        absolute_expires_at=now + timedelta(days=30),
    )
    repository.session_record = record
    return record


def _user() -> User:
    return User(
        id=uuid.uuid4(),
        email="student@example.com",
        password_hash="argon2:correct horse battery staple",  # noqa: S106
        status="active",
        email_verified_at=datetime.now(tz=UTC),
    )


def test_password_policy_rejects_weak_passwords() -> None:
    with pytest.raises(PasswordPolicyError):
        validate_password("short")
    with pytest.raises(PasswordPolicyError):
        validate_password("password123")
    validate_password("correct horse battery staple")


def test_opaque_tokens_are_hashed_and_compared_safely() -> None:
    token = generate_token()
    hashed = hash_token(token, "pepper")
    assert len(token) >= 32
    assert hashed != token
    assert constant_time_equal(hashed, hash_token(token, "pepper"))
    assert not constant_time_equal(hashed, hash_token("other", "pepper"))
    assert csrf_token(token, "csrf") != token


def test_registration_creates_pending_user_and_verification_token(
    settings: Settings,
) -> None:
    repository = FakeRepository(_user())
    repository.user.status = "pending_verification"
    repository.user.email_verified_at = None
    service, _, _ = _service(settings, repository)

    result = service.register(
        MagicMock(spec=Session),
        email="Student@example.com",
        password="correct horse battery staple",  # noqa: S106
        ip_address="127.0.0.1",
    )

    assert result.user.status == "pending_verification"
    assert result.user.email == "student@example.com"
    assert result.verification_token
    assert repository.created_tokens[0][0] == "email_verification"


def test_login_issues_access_and_refresh_tokens(settings: Settings) -> None:
    repository = FakeRepository(_user())
    repository.login_identity_value = {
        "user_id": repository.user.id,
        "password_hash": "argon2:correct horse battery staple",
        "status": "active",
        "email_verified_at": datetime.now(tz=UTC),
    }
    service, _, _ = _service(settings, repository)

    result = service.login(
        MagicMock(spec=Session),
        email="student@example.com",
        password="correct horse battery staple",  # noqa: S106
        ip_address="127.0.0.1",
    )

    assert result.access_token
    assert result.refresh_token
    assert result.csrf_token
    assert result.user.roles == ("student",)


def test_login_rejects_invalid_credentials(settings: Settings) -> None:
    repository = FakeRepository(_user())
    repository.login_identity_value = {
        "user_id": repository.user.id,
        "password_hash": "argon2:correct horse battery staple",
        "status": "active",
        "email_verified_at": datetime.now(tz=UTC),
    }
    service, _, _ = _service(settings, repository)
    db_session = MagicMock(spec=Session)

    with pytest.raises(ProblemException) as exc_info:
        service.login(
            db_session,
            email="student@example.com",
            password="wrong password",  # noqa: S106
            ip_address="127.0.0.1",
        )

    assert exc_info.value.code == "invalid_credentials"
    db_session.commit.assert_called_once()


def test_refresh_rotates_tokens(settings: Settings) -> None:
    repository = FakeRepository(_user())
    now = datetime.now(tz=UTC)
    record = UserSession(
        user_id=repository.user.id,
        token_hash="old-access",  # noqa: S106
        expires_at=now + timedelta(minutes=15),
        refresh_token_hash="old-refresh",  # noqa: S106
        csrf_token_hash=hash_token(
            csrf_token("old-access", settings.csrf_secret.get_secret_value()),
            settings.session_pepper.get_secret_value(),
        ),
        refresh_expires_at=now + timedelta(days=30),
        idle_expires_at=now + timedelta(hours=12),
        absolute_expires_at=now + timedelta(days=30),
    )
    repository.session_record = record
    repository.refresh_lookup = {
        "user_id": repository.user.id,
        "session_id": record.id,
        "replay": False,
    }
    service, _, _ = _service(settings, repository)
    csrf = csrf_token("old-access", settings.csrf_secret.get_secret_value())

    result = service.refresh(
        MagicMock(spec=Session),
        refresh_token="old-refresh",  # noqa: S106
        csrf=csrf,
    )

    assert result.access_token != "old-access"  # noqa: S105
    assert result.refresh_token != "old-refresh"  # noqa: S105


def test_password_reset_consumes_token_and_revokes_sessions(
    settings: Settings,
) -> None:
    repository = FakeRepository(_user())
    service, _, _ = _service(settings, repository)

    service.confirm_password_reset(
        MagicMock(spec=Session),
        token="reset-token",  # noqa: S106
        password="new correct horse battery staple",  # noqa: S106
    )

    assert repository.password_hash == "argon2:new correct horse battery staple"  # noqa: S105
    assert repository.revoked == [repository.user.id]


def test_reauth_and_account_deletion_require_current_csrf(
    settings: Settings,
) -> None:
    repository = FakeRepository(_user())
    access_token = "access-token"  # noqa: S105
    csrf = csrf_token(access_token, settings.csrf_secret.get_secret_value())
    record = _session_record(
        settings,
        repository,
        access_token=access_token,
        csrf=csrf,
    )
    service, _, _ = _service(settings, repository)
    db_session = MagicMock(spec=Session)

    service.reauth(
        db_session,
        access_token=access_token,
        csrf=csrf,
        password="correct horse battery staple",  # noqa: S106
    )
    record.reauthenticated_at = datetime.now(tz=UTC)
    service.delete_account(
        db_session,
        access_token=access_token,
        csrf=csrf,
        confirmation="DELETE",
    )

    assert repository.reauthenticated == [record.id]
    assert repository.deleted


def test_reauth_rejects_invalid_csrf(settings: Settings) -> None:
    repository = FakeRepository(_user())
    access_token = "access-token"  # noqa: S105
    csrf = csrf_token(access_token, settings.csrf_secret.get_secret_value())
    _session_record(
        settings,
        repository,
        access_token=access_token,
        csrf=csrf,
    )
    service, _, _ = _service(settings, repository)

    with pytest.raises(ProblemException) as exc_info:
        service.reauth(
            MagicMock(spec=Session),
            access_token=access_token,
            csrf="wrong-csrf",
            password="correct horse battery staple",  # noqa: S106
        )

    assert exc_info.value.code == "csrf_invalid"


def test_rate_limit_fails_closed(settings: Settings) -> None:
    repository = FakeRepository(_user())
    service, _, _ = _service(settings, repository)
    service._rate_limiter = FakeRateLimiter(allow=False)

    with pytest.raises(ProblemException) as exc_info:
        service.register(
            MagicMock(spec=Session),
            email="student@example.com",
            password="correct horse battery staple",  # noqa: S106
            ip_address="127.0.0.1",
        )

    assert exc_info.value.code == "rate_limited"
