"""Language qualification persistence and validation tests."""

from __future__ import annotations

import importlib
import uuid
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.db import Base
from scholar.core.errors import ProblemException
from scholar.modules.profiles.application.language_service import (
    LanguageQualificationService,
)
from scholar.modules.profiles.infrastructure.language_repository import (
    LanguageQualificationRepository,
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
        "language": "English",
        "test": "ielts",
        "scores": {"overall": 7.5},
        "taken_on": "2025-01-01",
        "expires_on": "2027-01-01",
        "overall_score": "7.5",
        "component_scores": {
            "listening": 8.0,
            "reading": 7.5,
            "writing": 7.0,
            "speaking": 7.5,
        },
        "verification_status": "verified",
        "document_id": None,
    }


def test_language_qualification_create_update_delete(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "language.db")
    service = LanguageQualificationService(LanguageQualificationRepository())
    session = factory()
    user_id = uuid.uuid4()

    created = service.create(session, user_id=user_id, values=_values())
    session.commit()
    updated = service.update(
        session,
        user_id=user_id,
        qualification_id=created.id,
        changes={"overall_score": "8.0"},
    )
    session.commit()

    assert updated.overall_score == 8
    assert len(service.list(session, user_id=user_id)) == 1
    service.delete(
        session,
        user_id=user_id,
        qualification_id=created.id,
    )
    session.commit()
    assert service.list(session, user_id=user_id) == []
    session.close()
    engine.dispose()


def test_language_qualification_validates_dates_and_score(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "invalid.db")
    service = LanguageQualificationService(LanguageQualificationRepository())
    session = factory()
    values = _values()
    values["taken_on"] = "2027-01-01"
    values["expires_on"] = "2025-01-01"

    try:
        service.create(session, user_id=uuid.uuid4(), values=values)
    except ProblemException as exc:
        assert exc.code == "invalid_test_dates"
    else:
        raise AssertionError("invalid test dates were accepted")

    values = _values()
    values["overall_score"] = "-1"
    try:
        service.create(session, user_id=uuid.uuid4(), values=values)
    except ProblemException as exc:
        assert exc.code == "invalid_overall_score"
    else:
        raise AssertionError("negative overall score was accepted")
    session.close()
    engine.dispose()


def test_language_qualification_owner_scope(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "owners.db")
    service = LanguageQualificationService(LanguageQualificationRepository())
    session = factory()
    owner_a = uuid.uuid4()
    owner_b = uuid.uuid4()

    service.create(session, user_id=owner_a, values=_values())
    service.create(session, user_id=owner_b, values=_values())
    session.commit()

    assert len(service.list(session, user_id=owner_a)) == 1
    assert len(service.list(session, user_id=owner_b)) == 1
    session.close()
    engine.dispose()
