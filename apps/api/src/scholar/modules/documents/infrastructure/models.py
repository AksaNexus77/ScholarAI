"""Document and immutable version persistence models."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    Date,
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

from scholar.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin, json_type


class StudentDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A logical document whose versions are append-only."""

    __tablename__ = "student_documents"
    __table_args__ = (
        CheckConstraint(
            "category IN ('academic_document', 'degree_certificate', "
            "'transcript', 'enrollment_certificate', 'language_certificate', "
            "'passport_identity', 'cv_resume', 'motivation_letter', "
            "'statement_of_purpose', 'recommendation_letter', 'research_paper', "
            "'research_proposal', 'publication', 'award_honor', "
            "'internship_employment_certificate', 'other_supporting_document')",
            name="category_valid",
        ),
        UniqueConstraint("id", "user_id"),
        ForeignKeyConstraint(
            ["current_version_id", "user_id"],
            ["document_versions.id", "document_versions.user_id"],
            ondelete="SET NULL",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
        Index("ix_student_documents_user_category", "user_id", "category"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(Text, nullable=False)
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class DocumentVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable file metadata and mutable processing state."""

    __tablename__ = "document_versions"
    __table_args__ = (
        CheckConstraint("number > 0", name="number_positive"),
        CheckConstraint("size > 0", name="size_positive"),
        CheckConstraint("length(sha256) = 64", name="sha256_length"),
        CheckConstraint(
            "scan_state IN ('pending', 'scanning', 'clean', 'infected', 'failed')",
            name="scan_state_valid",
        ),
        UniqueConstraint("document_id", "number"),
        UniqueConstraint("id", "user_id"),
        ForeignKeyConstraint(
            ["document_id", "user_id"],
            ["student_documents.id", "student_documents.user_id"],
            ondelete="CASCADE",
        ),
        Index("ix_document_versions_user_expires", "user_id", "expires_on"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    file_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    mime: Mapped[str] = mapped_column(Text, nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    extracted: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    scan_state: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'pending'")
    )
