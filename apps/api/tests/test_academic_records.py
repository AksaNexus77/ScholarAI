"""Academic record persistence and validation tests."""

from __future__ import annotations

import importlib
import uuid
from decimal import Decimal
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.db import Base
from scholar.core.errors import ProblemException
from scholar.modules.profiles.application.academic_service import AcademicRecordService
from scholar.modules.profiles.infrastructure.academic_repository import (
    AcademicRecordRepository,
)


def _factory(path: Path) -> tuple[sessionmaker[Session], Engine]:
    importlib.import_module("scholar.modules.identity.infrastructure.models")
    importlib.import_module("scholar.modules.documents.infrastructure.models")
    importlib.import_module("scholar.modules.scholarships.infrastructure.models")
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, class_=Session), engine


def _values() -> dict[str, object]:
    return {
        "level": "masters",
        "qualification": "MSc",
        "institution": "Example University",
        "department": "Computer Science",
        "major": "Artificial Intelligence",
        "grade": "3.8",
        "scale": "4.0",
        "grading_system": "gpa",
        "grade_label": None,
        "year": 2025,
        "start_date": "2023-09-01",
        "end_date": "2025-06-30",
        "graduation_status": "graduated",
        "achievements": {"honors": True},
        "is_current": False,
    }


def test_academic_record_create_get_update_and_delete(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "records.db")
    service = AcademicRecordService(AcademicRecordRepository())
    session = factory()
    user_id = uuid.uuid4()

    created = service.create(session, user_id=user_id, values=_values())
    session.commit()
    updated = service.update(
        session,
        user_id=user_id,
        record_id=created.id,
        changes={"institution": "New University", "grade": "3.9"},
    )
    session.commit()
    records = service.list(session, user_id=user_id)
    service.delete(session, user_id=user_id, record_id=created.id)
    session.commit()

    assert updated.institution == "New University"
    assert updated.grade == Decimal("3.9")
    assert len(records) == 1
    assert service.list(session, user_id=user_id) == []
    session.close()
    engine.dispose()


def test_academic_record_rejects_invalid_grade_and_dates(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "invalid.db")
    service = AcademicRecordService(AcademicRecordRepository())
    session = factory()
    values = _values()
    values["grade"] = "4.5"
    values["scale"] = "4.0"

    try:
        service.create(session, user_id=uuid.uuid4(), values=values)
    except ProblemException as exc:
        assert exc.code == "invalid_grade_scale"
    else:
        raise AssertionError("invalid grade was accepted")

    values = _values()
    values["start_date"] = "2025-09-01"
    values["end_date"] = "2025-06-30"
    try:
        service.create(session, user_id=uuid.uuid4(), values=values)
    except ProblemException as exc:
        assert exc.code == "invalid_study_dates"
    else:
        raise AssertionError("invalid study dates were accepted")
    session.close()
    engine.dispose()


def test_academic_record_owner_filter(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "owners.db")
    service = AcademicRecordService(AcademicRecordRepository())
    session = factory()
    owner_a = uuid.uuid4()
    owner_b = uuid.uuid4()

    service.create(session, user_id=owner_a, values=_values())
    service.create(session, user_id=owner_b, values=_values())
    session.commit()

    assert len(service.list(session, user_id=owner_a)) == 1
    assert len(service.list(session, user_id=owner_b)) == 1
    try:
        service.delete(
            session,
            user_id=owner_a,
            record_id=uuid.uuid4(),
        )
    except ProblemException as exc:
        assert exc.code == "academic_record_not_found"
    else:
        raise AssertionError("cross-owner delete was accepted")
    session.close()
    engine.dispose()
