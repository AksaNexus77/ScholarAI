"""SQLAlchemy persistence repository for identity authentication."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TypedDict, cast

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from scholar.core.db import set_current_user
from scholar.modules.identity.infrastructure.models import (
    OneTimeToken,
    Role,
    User,
    UserRole,
    UserSession,
)


class LoginIdentity(TypedDict):
    """Identity fields needed for password verification."""

    user_id: uuid.UUID
    password_hash: str | None
    status: str
    email_verified_at: datetime | None


class RefreshLookup(TypedDict):
    """Refresh-token lookup result."""

    user_id: uuid.UUID
    session_id: uuid.UUID
    replay: bool


class IdentityRepository:
    """Own identity storage operations and security-definer lookups."""

    def register(self, session: Session, email: str, password_hash: str) -> uuid.UUID:
        """Create a pending student account through the registration function."""
        result = session.execute(
            text(
                "SELECT auth_register_user(:email, :password_hash) "
                "FROM (VALUES (1)) AS ignored"
            ),
            {"email": email, "password_hash": password_hash},
        )
        return cast(uuid.UUID, result.scalar_one())

    def login_identity(self, session: Session, email: str) -> LoginIdentity | None:
        """Look up login fields before the caller has an authenticated context."""
        row = session.execute(
            text(
                "SELECT user_id, password_hash, status, email_verified_at "
                "FROM auth_lookup_login(:email)"
            ),
            {"email": email},
        ).mappings().first()
        if row is None:
            return None
        return {
            "user_id": row["user_id"],
            "password_hash": row["password_hash"],
            "status": row["status"],
            "email_verified_at": row["email_verified_at"],
        }

    def lookup_user_id(self, session: Session, email: str) -> uuid.UUID | None:
        """Return a user id for a public email lookup."""
        return session.execute(
            text("SELECT auth_lookup_user_id(:email)"),
            {"email": email},
        ).scalar_one_or_none()

    def lookup_access_session(
        self, session: Session, access_token_hash: str
    ) -> uuid.UUID | None:
        """Resolve a live access token hash before setting RLS context."""
        return session.execute(
            text("SELECT auth_lookup_access_session(:token_hash)"),
            {"token_hash": access_token_hash},
        ).scalar_one_or_none()

    def lookup_refresh_session(
        self, session: Session, refresh_token_hash: str
    ) -> RefreshLookup | None:
        """Resolve a live refresh token and detect replay."""
        row = session.execute(
            text(
                "SELECT user_id, session_id, replay "
                "FROM auth_lookup_refresh_session(:token_hash)"
            ),
            {"token_hash": refresh_token_hash},
        ).mappings().first()
        if row is None:
            return None
        return {
            "user_id": row["user_id"],
            "session_id": row["session_id"],
            "replay": row["replay"],
        }

    def lookup_one_time_token(
        self,
        session: Session,
        *,
        purpose: str,
        token_hash: str,
    ) -> uuid.UUID | None:
        """Resolve a live one-time token before setting RLS context."""
        return session.execute(
            text(
                "SELECT auth_lookup_one_time_token(:purpose, :token_hash)"
            ),
            {"purpose": purpose, "token_hash": token_hash},
        ).scalar_one_or_none()

    def bind_user(self, session: Session, user_id: uuid.UUID) -> None:
        """Set the transaction-local RLS subject."""
        set_current_user(session, user_id)

    def get_user(self, session: Session, user_id: uuid.UUID) -> User | None:
        """Return an owner-scoped user."""
        return session.get(User, user_id)

    def get_roles(self, session: Session, user_id: uuid.UUID) -> list[str]:
        """Return owner-scoped role names."""
        statement = (
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id)
            .order_by(Role.name)
        )
        return list(session.scalars(statement))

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
        """Persist a new access/refresh session pair."""
        record = UserSession(
            user_id=user_id,
            token_hash=access_hash,
            expires_at=access_expires_at,
            refresh_token_hash=refresh_hash,
            csrf_token_hash=csrf_hash,
            refresh_expires_at=refresh_expires_at,
            idle_expires_at=idle_expires_at,
            absolute_expires_at=absolute_expires_at,
            last_seen_at=datetime.now(tz=access_expires_at.tzinfo),
        )
        session.add(record)
        session.flush()
        return record

    def get_session_by_access_hash(
        self, session: Session, access_hash: str
    ) -> UserSession | None:
        """Return the owner-scoped session for an access hash."""
        statement = select(UserSession).where(UserSession.token_hash == access_hash)
        return session.scalars(statement).first()

    def get_session_by_id(
        self, session: Session, session_id: uuid.UUID
    ) -> UserSession | None:
        """Return an owner-scoped session by id."""
        return session.get(UserSession, session_id)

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
        """Rotate access and refresh tokens for one session."""
        record = session.get(UserSession, session_id)
        if record is None:
            raise LookupError("session not found")
        record.token_hash = access_hash
        record.refresh_token_hash = refresh_hash
        record.csrf_token_hash = csrf_hash
        record.expires_at = access_expires_at
        record.refresh_expires_at = refresh_expires_at
        record.idle_expires_at = idle_expires_at
        record.previous_refresh_hash = previous_refresh_hash
        record.rotated_at = datetime.now(tz=access_expires_at.tzinfo)
        record.last_seen_at = record.rotated_at
        session.flush()
        return record

    def revoke_session(self, session: Session, session_id: uuid.UUID) -> None:
        """Revoke one session."""
        record = session.get(UserSession, session_id)
        if record is None:
            raise LookupError("session not found")
        record.revoked_at = datetime.now(tz=record.expires_at.tzinfo)

    def revoke_all_sessions(self, session: Session, user_id: uuid.UUID) -> None:
        """Revoke all sessions for one user."""
        now = datetime.now(tz=UTC)
        session.execute(
            update(UserSession)
            .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    def mark_reauthenticated(
        self, session: Session, session_id: uuid.UUID
    ) -> None:
        """Record a fresh sign-in for sensitive actions."""
        record = session.get(UserSession, session_id)
        if record is None:
            raise LookupError("session not found")
        record.reauthenticated_at = datetime.now(tz=record.expires_at.tzinfo)

    def create_one_time_token(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        purpose: str,
        token_hash: str,
        expires_at: datetime,
    ) -> OneTimeToken:
        """Persist a hashed one-time token."""
        record = OneTimeToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        session.add(record)
        session.flush()
        return record

    def consume_one_time_token(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        purpose: str,
        token_hash: str,
    ) -> OneTimeToken:
        """Consume a live one-time token."""
        statement = select(OneTimeToken).where(
            OneTimeToken.user_id == user_id,
            OneTimeToken.purpose == purpose,
            OneTimeToken.token_hash == token_hash,
            OneTimeToken.consumed_at.is_(None),
        )
        record = session.scalars(statement).first()
        if record is None:
            raise LookupError("one-time token not found")
        record.consumed_at = datetime.now(tz=record.expires_at.tzinfo)
        session.flush()
        return record

    def activate_user(self, session: Session, user_id: uuid.UUID) -> User:
        """Activate a verified account."""
        user = session.get(User, user_id)
        if user is None:
            raise LookupError("user not found")
        user.status = "active"
        user.email_verified_at = datetime.now(tz=user.created_at.tzinfo)
        session.flush()
        return user

    def set_password(
        self, session: Session, user_id: uuid.UUID, password_hash: str
    ) -> User:
        """Replace a user's password hash."""
        user = session.get(User, user_id)
        if user is None:
            raise LookupError("user not found")
        user.password_hash = password_hash
        session.flush()
        return user

    def delete_user(self, session: Session, user_id: uuid.UUID) -> None:
        """Delete a user and dependent personal rows."""
        user = session.get(User, user_id)
        if user is None:
            raise LookupError("user not found")
        session.delete(user)
