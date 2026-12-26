"""Profile completion and readiness tests."""

from __future__ import annotations

import importlib
import uuid
from datetime import date
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.config import Settings
from scholar.core.db import Base
from scholar.modules.documents.application.service import DocumentService
from scholar.modules.documents.infrastructure.repository import DocumentRepository
from scholar.modules.documents.infrastructure.storage import LocalDocumentStorage
from scholar.modules.profiles.application.academic_service import AcademicRecordService
from scholar.modules.profiles.application.completion_service import CompletionService
from scholar.modules.profiles.application.service import ProfileService
from scholar.modules.profiles.infrastructure.academic_repository import (
    AcademicRecordRepository,
)
from scholar.modules.profiles.infrastructure.completion_repository import (
    CompletionRepository,
)
from scholar.modules.profiles.infrastructure.repository import ProfileRepository


def _factory(path: Path) -> tuple[sessionmaker[Session], Engine]:
    importlib.import_module("scholar.modules.identity.infrastructure.models")
    importlib.import_module("scholar.modules.documents.infrastructure.models")
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, class_=Session), engine


def _profile_values() -> dict[str, object]:
    return {
        "name": "A. Student",
        "nationality": "British",
        "country": "United Kingdom",
        "contact": {"email": "student@example.com"},
        "dob": date(2000, 1, 1),
        "address": "10 Example Street",
        "educational_goals": "Climate policy",
        "privacy_settings": {},
    }


def _academic_values() -> dict[str, object]:
    return {
        "level": "masters",
        "qualification": "MSc",
        "institution": "Example University",
        "department": "Computer Science",
        "major": "AI",
        "grade": "3.8",
        "scale": "4.0",
        "grading_system": "gpa",
        "grade_label": None,
        "year": 2025,
        "start_date": "2023-09-01",
        "end_date": "2025-06-30",
        "graduation_status": "graduated",
        "achievements": {},
        "is_current": False,
    }


def test_profile_completion_uses_persisted_data(
    settings: Settings,
    tmp_path: Path,
) -> None:
    factory, engine = _factory(tmp_path / "completion.db")
    session = factory()
    user_id = uuid.uuid4()
    ProfileService(ProfileRepository()).create(
        session,
        user_id=user_id,
        values=_profile_values(),
    )
    AcademicRecordService(AcademicRecordRepository()).create(
        session,
        user_id=user_id,
        values=_academic_values(),
    )
    resolved = settings.model_copy(update={"object_storage_root": tmp_path / "storage"})
    DocumentService(
        resolved,
        DocumentRepository(),
        LocalDocumentStorage(resolved),
    ).create(
        session,
        user_id=user_id,
        category="transcript",
        file_name="transcript.pdf",
        content=b"%PDF-1.7\ncomplete",
        mime="application/pdf",
        expires_on=None,
    )
    session.commit()

    completion = CompletionService(CompletionRepository()).calculate(
        session,
        user_id=user_id,
    )

    assert completion.overall_percentage == 60
    assert completion.ready_for_discovery
    sections = {section["name"]: section for section in completion.sections}
    assert sections["personal"]["complete"]
    assert sections["academic"]["complete"]
    assert sections["documents"]["complete"]
    assert not sections["professional"]["complete"]
    assert not sections["language"]["complete"]
    session.close()
    engine.dispose()


def test_profile_completion_is_incomplete_without_profile(
    settings: Settings,
    tmp_path: Path,
) -> None:
    factory, engine = _factory(tmp_path / "empty.db")
    session = factory()
    completion = CompletionService(CompletionRepository()).calculate(
        session,
        user_id=uuid.uuid4(),
    )

    assert completion.overall_percentage == 0
    assert not completion.ready_for_discovery
    personal = next(section for section in completion.sections if section["name"] == "personal")
    assert personal["missing_fields"] == (
        "name",
        "nationality",
        "country",
        "contact",
        "dob",
        "address",
    )
    session.close()
    engine.dispose()
