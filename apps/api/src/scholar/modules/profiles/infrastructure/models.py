"""Student profile and academic-field persistence models."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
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


class StudentProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One editable profile per student account."""

    __tablename__ = "student_profiles"
    __table_args__ = (UniqueConstraint("user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str | None] = mapped_column(Text, nullable=True)
    nationality: Mapped[str | None] = mapped_column(Text, nullable=True)
    residence: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact: Mapped[dict[str, object] | None] = mapped_column(json_type(), nullable=True)
    dob: Mapped[date | None] = mapped_column(Date, nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    research_interests: Mapped[str | None] = mapped_column(Text, nullable=True)
    privacy_settings: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )


class AcademicRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A student's academic credential or in-progress study."""

    __tablename__ = "academic_records"
    __table_args__ = (
        CheckConstraint(
            "level IN ('bachelors', 'masters', 'other')",
            name="level_valid",
        ),
        CheckConstraint(
            "(grade IS NULL AND scale IS NULL) OR "
            "(grade IS NOT NULL AND scale IS NOT NULL AND grade >= 0 "
            "AND scale > 0 AND grade <= scale)",
            name="grade_scale_valid",
        ),
        CheckConstraint(
            "grading_system IN ('gpa', 'percentage', 'letter', 'custom')",
            name="grading_system_valid",
        ),
        CheckConstraint(
            "graduation_status IN ('in_progress', 'graduated', 'withdrawn', 'other')",
            name="graduation_status_valid",
        ),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="study_date_range_valid",
        ),
        Index("ix_academic_records_user_id", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    level: Mapped[str] = mapped_column(Text, nullable=False)
    qualification: Mapped[str | None] = mapped_column(Text, nullable=True)
    institution: Mapped[str | None] = mapped_column(Text, nullable=True)
    department: Mapped[str | None] = mapped_column(Text, nullable=True)
    major: Mapped[str | None] = mapped_column(Text, nullable=True)
    grade: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    scale: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    grading_system: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'custom'")
    )
    grade_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    graduation_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'in_progress'")
    )
    achievements: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    is_current: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )


class LanguageQualification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A language test result, optionally backed by a student document."""

    __tablename__ = "language_qualifications"
    __table_args__ = (
        CheckConstraint(
            "test IN ('ielts', 'toefl', 'pte', 'duolingo', 'other')",
            name="test_valid",
        ),
        CheckConstraint(
            "verification_status IN ('pending', 'verified', 'rejected')",
            name="verification_status_valid",
        ),
        CheckConstraint(
            "expires_on IS NULL OR taken_on IS NULL OR expires_on >= taken_on",
            name="test_date_range_valid",
        ),
        ForeignKeyConstraint(
            ["document_id", "user_id"],
            ["student_documents.id", "student_documents.user_id"],
            ondelete="SET NULL",
        ),
        Index("ix_language_qualifications_user_expires", "user_id", "expires_on"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    language: Mapped[str] = mapped_column(Text, nullable=False)
    test: Mapped[str] = mapped_column(Text, nullable=False)
    scores: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    taken_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    overall_score: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 4), nullable=True
    )
    component_scores: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    verification_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'pending'")
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class Skill(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A simple student skill."""

    __tablename__ = "skills"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)


class Experience(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A work, project, publication, award, or other experience."""

    __tablename__ = "experiences"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('work', 'internship', 'project', 'leadership', "
            "'volunteer', 'publication', 'award', 'other')",
            name="kind_valid",
        ),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="date_range_valid",
        ),
        ForeignKeyConstraint(
            ["document_id", "user_id"],
            ["student_documents.id", "student_documents.user_id"],
            ondelete="SET NULL",
        ),
        Index("ix_experiences_user_kind", "user_id", "kind"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    organisation: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    responsibilities: Mapped[list[str]] = mapped_column(
        json_type(), nullable=False, server_default=text("'[]'")
    )
    achievements: Mapped[list[str]] = mapped_column(
        json_type(), nullable=False, server_default=text("'[]'")
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class AcademicField(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Hierarchical academic taxonomy."""

    __tablename__ = "academic_fields"
    __table_args__ = (
        CheckConstraint(
            "level IN ('category', 'discipline', 'specialization', "
            "'sub_specialization')",
            name="level_valid",
        ),
        CheckConstraint(
            "(level = 'category' AND parent_id IS NULL) OR "
            "(level != 'category' AND parent_id IS NOT NULL)",
            name="category_parent_valid",
        ),
        UniqueConstraint(
            "parent_id",
            "name",
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_academic_fields_parent_id", "parent_id"),
    )

    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("academic_fields.id", ondelete="RESTRICT"), nullable=True
    )
    level: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)


class PreferredField(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A student-selected taxonomy field or custom text preference."""

    __tablename__ = "preferred_fields"
    __table_args__ = (
        CheckConstraint(
            "(field_id IS NOT NULL) <> (custom_text IS NOT NULL)",
            name="exactly_one_field_choice",
        ),
        Index(
            "uq_preferred_fields_user_field",
            "user_id",
            "field_id",
            unique=True,
            postgresql_where=text("field_id IS NOT NULL"),
        ),
        Index(
            "uq_preferred_fields_user_custom_lower",
            "user_id",
            func.lower(text("custom_text")),
            unique=True,
            postgresql_where=text("custom_text IS NOT NULL"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    field_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("academic_fields.id", ondelete="RESTRICT"), nullable=True
    )
    custom_text: Mapped[str | None] = mapped_column(Text, nullable=True)
