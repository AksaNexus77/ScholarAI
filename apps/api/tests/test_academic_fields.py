"""Academic field hierarchy and preference tests."""

from __future__ import annotations

import importlib
import uuid
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.db import Base
from scholar.modules.profiles.application.fields_service import AcademicFieldService
from scholar.modules.profiles.infrastructure.field_repository import (
    AcademicFieldRepository,
)
from scholar.modules.profiles.infrastructure.models import AcademicField


def _factory(path: Path) -> tuple[sessionmaker[Session], Engine]:
    importlib.import_module("scholar.modules.identity.infrastructure.models")
    importlib.import_module("scholar.modules.documents.infrastructure.models")
    importlib.import_module("scholar.modules.scholarships.infrastructure.models")
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, class_=Session), engine


def _create_hierarchy(
    session: Session,
) -> tuple[AcademicField, AcademicField, AcademicField, AcademicField]:
    category = AcademicField(level="category", name="Computer Science")
    session.add(category)
    session.flush()
    discipline = AcademicField(
        parent_id=category.id,
        level="discipline",
        name="Artificial Intelligence",
    )
    session.add(discipline)
    session.flush()
    specialization = AcademicField(
        parent_id=discipline.id,
        level="specialization",
        name="Machine Learning",
    )
    session.add(specialization)
    session.flush()
    sub_specialization = AcademicField(
        parent_id=specialization.id,
        level="sub_specialization",
        name="Deep Learning",
    )
    session.add(sub_specialization)
    session.flush()
    return category, discipline, specialization, sub_specialization


def test_search_and_hierarchical_navigation(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "search.db")
    service = AcademicFieldService(AcademicFieldRepository())
    session = factory()
    category, discipline, _, _ = _create_hierarchy(session)
    session.commit()

    fields, total, _ = service.search(
        session,
        query="Artificial",
        level="discipline",
        parent_id=category.id,
        cursor=0,
        limit=50,
    )

    assert total == 1
    assert fields[0].id == discipline.id
    assert fields[0].parent_id == category.id
    session.close()
    engine.dispose()


def test_preferences_are_owner_scoped_and_atomic(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "preferences.db")
    service = AcademicFieldService(AcademicFieldRepository())
    session = factory()
    category, discipline, _, _ = _create_hierarchy(session)
    session.commit()
    owner_a = uuid.uuid4()
    owner_b = uuid.uuid4()

    service.replace_preferences(
        session,
        user_id=owner_a,
        field_ids=[category.id, discipline.id],
        custom_texts=["Climate policy"],
    )
    service.replace_preferences(
        session,
        user_id=owner_b,
        field_ids=[discipline.id],
        custom_texts=[],
    )
    session.commit()

    owner_a_preferences = service.list_preferences(session, user_id=owner_a)
    owner_b_preferences = service.list_preferences(session, user_id=owner_b)

    assert len(owner_a_preferences) == 3
    assert len(owner_b_preferences) == 1
    assert any(preference.custom_text == "Climate policy" for preference in owner_a_preferences)
    session.close()
    engine.dispose()


def test_duplicate_preferences_are_rejected(tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "duplicates.db")
    service = AcademicFieldService(AcademicFieldRepository())
    session = factory()
    category, _, _, _ = _create_hierarchy(session)
    session.commit()

    try:
        service.replace_preferences(
            session,
            user_id=uuid.uuid4(),
            field_ids=[category.id, category.id],
            custom_texts=[],
        )
    except Exception as exc:
        assert exc.__class__.__name__ == "ProblemException"
        assert exc.code == "duplicate_preference"  # type: ignore[attr-defined]
    else:
        raise AssertionError("duplicate field preference was accepted")
    session.close()
    engine.dispose()
