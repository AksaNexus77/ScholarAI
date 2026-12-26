"""Persistence repository for owner-scoped documents."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.modules.documents.infrastructure.models import (
    DocumentVersion,
    StudentDocument,
)


class DocumentRepository:
    """Owner-scoped document and version persistence."""

    def list(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[StudentDocument]:
        """List one student's documents."""
        statement = (
            select(StudentDocument)
            .where(
                StudentDocument.user_id == user_id,
                StudentDocument.deleted_at.is_(None),
            )
            .order_by(StudentDocument.created_at.desc())
        )
        return list(session.scalars(statement))

    def get(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> StudentDocument | None:
        """Get one owner-scoped document."""
        statement = select(StudentDocument).where(
            StudentDocument.id == document_id,
            StudentDocument.user_id == user_id,
            StudentDocument.deleted_at.is_(None),
        )
        return session.scalars(statement).first()

    def create(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        category: str,
    ) -> StudentDocument:
        """Create a logical document."""
        document = StudentDocument(user_id=user_id, category=category)
        session.add(document)
        session.flush()
        return document

    def add_version(
        self,
        session: Session,
        *,
        document: StudentDocument,
        file_name: str,
        storage_key: str,
        sha256: str,
        mime: str,
        size: int,
        expires_on: date | None,
    ) -> DocumentVersion:
        """Add an immutable version and make it current."""
        latest = session.scalars(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document.id)
            .order_by(DocumentVersion.number.desc())
            .limit(1)
        ).first()
        version = DocumentVersion(
            document_id=document.id,
            user_id=document.user_id,
            number=(latest.number + 1) if latest is not None else 1,
            file_name=file_name,
            storage_key=storage_key,
            sha256=sha256,
            mime=mime,
            size=size,
            expires_on=expires_on,
        )
        session.add(version)
        session.flush()
        document.current_version_id = version.id
        session.flush()
        return version

    def get_version(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        version_id: uuid.UUID | None,
    ) -> DocumentVersion | None:
        """Get a current or specified owner-scoped version."""
        document = self.get(session, user_id=user_id, document_id=document_id)
        if document is None:
            return None
        target_id = version_id or document.current_version_id
        if target_id is None:
            return None
        statement = select(DocumentVersion).where(
            DocumentVersion.id == target_id,
            DocumentVersion.document_id == document.id,
            DocumentVersion.user_id == user_id,
        )
        return session.scalars(statement).first()

    def soft_delete(
        self,
        session: Session,
        *,
        document: StudentDocument,
    ) -> None:
        """Soft-delete a document."""
        document.deleted_at = datetime.now(tz=document.created_at.tzinfo)
        document.current_version_id = None
