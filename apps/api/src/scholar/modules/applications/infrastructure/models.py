"""Application, immutable version, approval, and submission persistence."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from scholar.core.db import (
    Base,
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    json_type,
)


class Application(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One application per student and scholarship cycle."""

    __tablename__ = "applications"
    __table_args__ = (
        CheckConstraint(
            "status IN ('discovered', 'verified', 'matched', 'preparing', "
            "'missing_information', 'ready_for_review', 'awaiting_approval', "
            "'submitted', 'submission_unconfirmed', 'under_review', "
            "'accepted', 'rejected')",
            name="status_valid",
        ),
        UniqueConstraint("user_id", "cycle_id"),
        UniqueConstraint("id", "user_id"),
        Index("ix_applications_user_status", "user_id", "status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    cycle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scholarship_cycles.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'discovered'"))


class ApplicationVersion(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Immutable hash-bound application snapshot."""

    __tablename__ = "application_versions"
    __table_args__ = (
        CheckConstraint("number > 0", name="number_positive"),
        CheckConstraint("length(hash) = 64", name="hash_length"),
        UniqueConstraint("application_id", "number"),
        UniqueConstraint("id", "user_id"),
        ForeignKeyConstraint(
            ["application_id", "user_id"],
            ["applications.id", "applications.user_id"],
            ondelete="CASCADE",
        ),
        Index("ix_application_versions_application_number", "application_id", "number"),
    )

    application_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    destination: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )


class ApplicationField(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """An immutable answer or declaration in an application version."""

    __tablename__ = "application_fields"
    __table_args__ = (
        CheckConstraint(
            "origin IN ('profile', 'ai_draft', 'student_edited', 'system')",
            name="origin_valid",
        ),
        UniqueConstraint("version_id", "key"),
        ForeignKeyConstraint(
            ["version_id", "user_id"],
            ["application_versions.id", "application_versions.user_id"],
            ondelete="CASCADE",
        ),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    origin: Mapped[str] = mapped_column(Text, nullable=False)


class ApplicationDocument(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A document version bound to an application version."""

    __tablename__ = "application_documents"
    __table_args__ = (
        UniqueConstraint(
            "version_id",
            "document_version_id",
            "requirement_id",
            postgresql_nulls_not_distinct=True,
        ),
        ForeignKeyConstraint(
            ["version_id", "user_id"],
            ["application_versions.id", "application_versions.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["document_version_id", "user_id"],
            ["document_versions.id", "document_versions.user_id"],
            ondelete="RESTRICT",
        ),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    document_version_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    requirement_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scholarship_requirements.id", ondelete="RESTRICT"), nullable=True
    )


class ApplicationApproval(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A single-use, 24-hour approval for one immutable version."""

    __tablename__ = "application_approvals"
    __table_args__ = (
        CheckConstraint("length(hash) = 64", name="hash_length"),
        CheckConstraint(
            "expires_at > created_at",
            name="expiry_after_created",
        ),
        UniqueConstraint("id", "user_id"),
        ForeignKeyConstraint(
            ["version_id", "user_id"],
            ["application_versions.id", "application_versions.user_id"],
            ondelete="CASCADE",
        ),
        Index(
            "uq_application_approvals_live_version",
            "version_id",
            unique=True,
            postgresql_where=text("consumed_at IS NULL AND voided_at IS NULL"),
            sqlite_where=text("consumed_at IS NULL AND voided_at IS NULL"),
        ),
        Index("ix_application_approvals_user_created", "user_id", "created_at"),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    void_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class SubmissionRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """The confirmation result of one approval."""

    __tablename__ = "submission_records"
    __table_args__ = (
        CheckConstraint(
            "state IN ('confirmed', 'unconfirmed')",
            name="state_valid",
        ),
        UniqueConstraint("approval_id"),
        ForeignKeyConstraint(
            ["approval_id", "user_id"],
            ["application_approvals.id", "application_approvals.user_id"],
            ondelete="CASCADE",
        ),
        Index("ix_submission_records_user_created", "user_id", "created_at"),
    )

    approval_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    state: Mapped[str] = mapped_column(Text, nullable=False)
    reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    receipt_key: Mapped[str | None] = mapped_column(Text, nullable=True)
