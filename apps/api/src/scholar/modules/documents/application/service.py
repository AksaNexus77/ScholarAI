"""Secure document upload, version, and download use cases."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from urllib.parse import quote

from sqlalchemy.orm import Session

from scholar.core.config import Settings
from scholar.core.errors import ProblemException
from scholar.modules.documents.infrastructure.models import (
    DocumentVersion,
    StudentDocument,
)
from scholar.modules.documents.infrastructure.repository import DocumentRepository
from scholar.modules.documents.infrastructure.storage import DocumentStorage

MIME_TYPES = {
    "application/pdf": ("pdf",),
    "image/png": ("png",),
    "image/jpeg": ("jpg", "jpeg"),
}
SIGNATURES = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)
CATEGORIES = frozenset(
    {
        "academic_document",
        "degree_certificate",
        "transcript",
        "enrollment_certificate",
        "language_certificate",
        "passport_identity",
        "cv_resume",
        "motivation_letter",
        "statement_of_purpose",
        "recommendation_letter",
        "research_paper",
        "research_proposal",
        "publication",
        "award_honor",
        "internship_employment_certificate",
        "other_supporting_document",
    }
)


@dataclass(frozen=True)
class DocumentDTO:
    """Document response data."""

    id: uuid.UUID
    user_id: uuid.UUID
    category: str
    current_version_id: uuid.UUID | None
    status: str
    file_name: str | None
    mime: str | None
    size: int | None
    sha256: str | None
    expires_on: date | None
    scan_state: str | None


@dataclass(frozen=True)
class DownloadDTO:
    """Signed private download response."""

    url: str
    expires_at: datetime


class DocumentService:
    """Validate, store, and persist owner-scoped documents."""

    def __init__(
        self,
        settings: Settings,
        repository: DocumentRepository,
        storage: DocumentStorage,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._storage = storage

    def list(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
    ) -> list[DocumentDTO]:
        """List owner-scoped documents."""
        return [
            self._dto(document, self._current_version(session, document))
            for document in self._repository.list(session, user_id=user_id)
        ]

    def create(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        category: str,
        file_name: str,
        content: bytes,
        mime: str,
        expires_on: date | None,
    ) -> DocumentDTO:
        """Validate and create a document plus its first version."""
        if category not in CATEGORIES:
            raise ProblemException(
                422,
                "invalid_document_category",
                "The document category is invalid.",
            )
        self._validate_file(content=content, mime=mime)
        document = self._repository.create(
            session,
            user_id=user_id,
            category=category,
        )
        version = self._store_version(
            session,
            document=document,
            file_name=file_name,
            content=content,
            mime=mime,
            expires_on=expires_on,
        )
        return self._dto(document, version)

    def add_version(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        file_name: str,
        content: bytes,
        mime: str,
        expires_on: date | None,
    ) -> DocumentDTO:
        """Add a new version to an owner-scoped document."""
        document = self._repository.get(
            session,
            user_id=user_id,
            document_id=document_id,
        )
        if document is None:
            raise ProblemException(
                404,
                "document_not_found",
                "The requested document was not found.",
            )
        self._validate_file(content=content, mime=mime)
        version = self._store_version(
            session,
            document=document,
            file_name=file_name,
            content=content,
            mime=mime,
            expires_on=expires_on,
        )
        return self._dto(document, version)

    def get(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> DocumentDTO:
        """Get one owner-scoped document."""
        document = self._repository.get(
            session,
            user_id=user_id,
            document_id=document_id,
        )
        if document is None:
            raise ProblemException(
                404,
                "document_not_found",
                "The requested document was not found.",
            )
        return self._dto(document, self._current_version(session, document))

    def soft_delete(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> None:
        """Soft-delete one owner-scoped document."""
        document = self._repository.get(
            session,
            user_id=user_id,
            document_id=document_id,
        )
        if document is None:
            raise ProblemException(
                404,
                "document_not_found",
                "The requested document was not found.",
            )
        self._repository.soft_delete(session, document=document)

    def download_url(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        version_id: uuid.UUID | None,
    ) -> DownloadDTO:
        """Create a signed private download URL."""
        version = self._repository.get_version(
            session,
            user_id=user_id,
            document_id=document_id,
            version_id=version_id,
        )
        if version is None:
            raise ProblemException(
                404,
                "document_not_found",
                "The requested document version was not found.",
            )
        expires_at = (datetime.now(tz=UTC) + timedelta(minutes=5)).replace(microsecond=0)
        token = self._storage.download_token(
            storage_key=version.storage_key,
            expires_at=expires_at,
        )
        return DownloadDTO(
            url=(
                f"{self._settings.scholar_base_url}/api/v1/documents/"
                f"{document_id}/download?version_id={version.id}"
                f"&expires_at={quote(expires_at.isoformat())}&token={token}"
            ),
            expires_at=expires_at,
        )

    def download(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        version_id: uuid.UUID,
        expires_at: datetime,
        token: str,
    ) -> tuple[bytes, str, str]:
        """Read a private document after signed-token verification."""
        version = self._repository.get_version(
            session,
            user_id=user_id,
            document_id=document_id,
            version_id=version_id,
        )
        if (
            version is None
            or expires_at <= datetime.now(tz=UTC)
            or not self._storage.verify_download_token(
                storage_key=version.storage_key,
                expires_at=expires_at,
                token=token,
            )
        ):
            raise ProblemException(
                404,
                "document_not_found",
                "The requested document was not found.",
            )
        return (
            self._storage.read(storage_key=version.storage_key),
            version.mime,
            version.file_name or "document",
        )

    def _store_version(
        self,
        session: Session,
        *,
        document: StudentDocument,
        file_name: str,
        content: bytes,
        mime: str,
        expires_on: date | None,
    ) -> DocumentVersion:
        storage_key = f"{document.user_id}/{uuid.uuid4().hex}"
        self._storage.store(
            user_id=document.user_id,
            storage_key=storage_key,
            content=content,
        )
        try:
            return self._repository.add_version(
                session,
                document=document,
                file_name=file_name,
                storage_key=storage_key,
                sha256=hashlib.sha256(content).hexdigest(),
                mime=mime,
                size=len(content),
                expires_on=expires_on,
            )
        except Exception:
            self._storage.delete(storage_key=storage_key)
            raise

    def _validate_file(self, *, content: bytes, mime: str) -> None:
        if len(content) > self._settings.object_storage_max_bytes:
            raise ProblemException(
                413,
                "file_too_large",
                "The document exceeds the maximum file size.",
            )
        if mime not in MIME_TYPES:
            raise ProblemException(
                415,
                "unsupported_media_type",
                "The document type is not supported.",
            )
        if not any(content.startswith(signature) for signature, _ in SIGNATURES):
            raise ProblemException(
                422,
                "invalid_file_content",
                "The document content does not match a supported file type.",
            )
        detected = next(
            (detected for signature, detected in SIGNATURES if content.startswith(signature)),
            None,
        )
        if detected != mime:
            raise ProblemException(
                422,
                "invalid_file_content",
                "The document content does not match the declared type.",
            )

    def _current_version(
        self,
        session: Session,
        document: StudentDocument,
    ) -> DocumentVersion | None:
        if document.current_version_id is None:
            return None
        return self._repository.get_version(
            session,
            user_id=document.user_id,
            document_id=document.id,
            version_id=document.current_version_id,
        )

    def _dto(
        self,
        document: StudentDocument,
        version: DocumentVersion | None,
    ) -> DocumentDTO:
        status = "available"
        if version is None:
            status = "missing"
        elif version.scan_state != "clean":
            status = "pending_review"
        elif version.expires_on is not None and version.expires_on < date.today():
            status = "expired"
        return DocumentDTO(
            id=document.id,
            user_id=document.user_id,
            category=document.category,
            current_version_id=document.current_version_id,
            status=status,
            file_name=version.file_name if version is not None else None,
            mime=version.mime if version is not None else None,
            size=version.size if version is not None else None,
            sha256=version.sha256 if version is not None else None,
            expires_on=version.expires_on if version is not None else None,
            scan_state=version.scan_state if version is not None else None,
        )
