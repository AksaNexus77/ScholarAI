"""Professional record persistence and validation tests."""

from __future__ import annotations

import importlib
import uuid
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.db import Base
from scholar.core.errors import ProblemException
from scholar.modules.profiles.application.professional_service import (
    ProfessionalRecordService,
)
from scholar.modules.profiles.infrastructure.professional_repository import (
    ProfessionalRecordRepository,
)


def _factory(path: Path) -> tuple[sessionmaker[Session], Engine]:
    importlib.import_module("scholar.modules.identity.infrastructure.models")
    importlib.import_module("scholar.modules.documents.infrastructure.models")
    importlib.import_module("scholar.modules.scholarships.infrastructure.models")
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, class_=Session), engine


def _experience_values() -> dict[str, object]:
    return {
        "kind": "work",
        "title": "Research Assistant",
        "organisation": "Example University",
        "start_date": "2024-01-01",
        "end_date": "2024-12-31",
        "detail": "Research and analysis",
        "responsibilities": ["Design experiments"],
        "achievements": ["Published a report"],
        "document_id": None,
    }


def test_experience_create_update_delete_and_owner_scope(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "experience.db")
    service = ProfessionalRecordService(ProfessionalRecordRepository())
    session = factory()
    owner_a = uuid.uuid4()
    owner_b = uuid.uuid4()

    created = service.create_experience(
        session,
        user_id=owner_a,
        values=_experience_values(),
    )
    service.create_experience(
        session,
        user_id=owner_b,
        values=_experience_values(),
    )
    session.commit()
    updated = service.update_experience(
        session,
        user_id=owner_a,
        experience_id=created.id,
        changes={"title": "Senior Research Assistant"},
    )
    session.commit()

    assert updated.title == "Senior Research Assistant"
    assert len(service.list_experiences(session, user_id=owner_a)) == 1
    assert len(service.list_experiences(session, user_id=owner_b)) == 1
    service.delete_experience(
        session,
        user_id=owner_a,
        experience_id=created.id,
    )
    session.commit()
    assert service.list_experiences(session, user_id=owner_a) == []
    session.close()
    engine.dispose()


def test_experience_date_validation(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "dates.db")
    service = ProfessionalRecordService(ProfessionalRecordRepository())
    session = factory()
    values = _experience_values()
    values["start_date"] = "2025-01-01"
    values["end_date"] = "2024-01-01"

    try:
        service.create_experience(
            session,
            user_id=uuid.uuid4(),
            values=values,
        )
    except ProblemException as exc:
        assert exc.code == "invalid_experience_dates"
    else:
        raise AssertionError("invalid experience dates were accepted")
    session.close()
    engine.dispose()


def test_skill_create_list_and_delete(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "skills.db")
    service = ProfessionalRecordService(ProfessionalRecordRepository())
    session = factory()
    user_id = uuid.uuid4()

    skill = service.create_skill(session, user_id=user_id, name="Python")
    session.commit()
    assert service.list_skills(session, user_id=user_id)[0].name == "Python"
    service.delete_skill(session, user_id=user_id, skill_id=skill.id)
    session.commit()
    assert service.list_skills(session, user_id=user_id) == []
    session.close()
    engine.dispose()
