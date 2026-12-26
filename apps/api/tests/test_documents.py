"""Secure document storage, versioning, and ownership tests."""

from __future__ import annotations

import importlib
import uuid
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.config import Settings
from scholar.core.db import Base
from scholar.core.errors import ProblemException
from scholar.modules.documents.application.service import DocumentService
from scholar.modules.documents.infrastructure.repository import DocumentRepository
from scholar.modules.documents.infrastructure.storage import LocalDocumentStorage


def _factory(path: Path) -> tuple[sessionmaker[Session], Engine]:
    importlib.import_module("scholar.modules.identity.infrastructure.models")
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, class_=Session), engine


def _service(settings: Settings, tmp_path: Path) -> DocumentService:
    resolved = settings.model_copy(update={"object_storage_root": tmp_path})
    return DocumentService(
        resolved,
        DocumentRepository(),
        LocalDocumentStorage(resolved),
    )


def test_document_upload_version_download_and_delete(
    settings: Settings,
    tmp_path: Path,
) -> None:
    factory, engine = _factory(tmp_path / "documents.db")
    service = _service(settings, tmp_path / "storage")
    session = factory()
    user_id = uuid.uuid4()
    content = b"%PDF-1.7\nsecure document"

    document = service.create(
        session,
        user_id=user_id,
        category="transcript",
        file_name="transcript.pdf",
        content=content,
        mime="application/pdf",
        expires_on=None,
    )
    session.commit()
    versioned = service.add_version(
        session,
        user_id=user_id,
        document_id=document.id,
        file_name="transcript-v2.pdf",
        content=content,
        mime="application/pdf",
        expires_on=None,
    )
    session.commit()
    download = service.download_url(
        session,
        user_id=user_id,
        document_id=document.id,
        version_id=versioned.current_version_id,
    )
    assert download.url.startswith("http://localhost:8000/api/v1/documents/")
    assert "expires_at=" in download.url
    assert "token=" in download.url

    service.soft_delete(session, user_id=user_id, document_id=document.id)
    session.commit()
    assert service.list(session, user_id=user_id) == []
    session.close()
    engine.dispose()


def test_document_rejects_invalid_type_and_size(
    settings: Settings,
    tmp_path: Path,
) -> None:
    factory, engine = _factory(tmp_path / "invalid.db")
    service = _service(settings, tmp_path / "storage")
    session = factory()

    with pytest.raises(ProblemException) as exc_info:
        service.create(
            session,
            user_id=uuid.uuid4(),
            category="transcript",
            file_name="bad.exe",
            content=b"MZ fake executable",
            mime="application/octet-stream",
            expires_on=None,
        )
    assert exc_info.value.code == "unsupported_media_type"

    with pytest.raises(ProblemException) as exc_info:
        service.create(
            session,
            user_id=uuid.uuid4(),
            category="transcript",
            file_name="large.pdf",
            content=b"%PDF-" + (b"x" * settings.object_storage_max_bytes),
            mime="application/pdf",
            expires_on=None,
        )
    assert exc_info.value.code == "file_too_large"
    session.close()
    engine.dispose()


def test_document_owner_scope_and_current_version(
    settings: Settings,
    tmp_path: Path,
) -> None:
    factory, engine = _factory(tmp_path / "owners.db")
    service = _service(settings, tmp_path / "storage")
    session = factory()
    owner_a = uuid.uuid4()
    owner_b = uuid.uuid4()

    document = service.create(
        session,
        user_id=owner_a,
        category="transcript",
        file_name="a.pdf",
        content=b"%PDF-1.7\na",
        mime="application/pdf",
        expires_on=None,
    )
    session.commit()

    assert document.status == "pending_review"
    assert document.current_version_id is not None
    with pytest.raises(ProblemException) as exc_info:
        service.get(session, user_id=owner_b, document_id=document.id)
    assert exc_info.value.code == "document_not_found"
    session.close()
    engine.dispose()
