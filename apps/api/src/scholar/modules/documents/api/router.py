"""Secure document HTTP routes."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.documents.api.schemas import (
    DocumentListResponse,
    DocumentResponse,
    DownloadURLResponse,
)
from scholar.modules.documents.application.service import (
    DocumentDTO,
    DocumentService,
)
from scholar.modules.identity.public import (
    CurrentUser,
    get_current_user,
    require_csrf,
)

router = APIRouter(prefix="/documents", tags=["documents"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _document_service(request: Request) -> DocumentService:
    return cast(DocumentService, request.app.state.document_service)


def _response(document: DocumentDTO) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        user_id=document.user_id,
        category=document.category,
        current_version_id=document.current_version_id,
        status=document.status,
        file_name=document.file_name,
        mime=document.mime,
        size=document.size,
        sha256=document.sha256,
        expires_on=document.expires_on,
        scan_state=document.scan_state,
    )


@router.get("")
async def list_documents(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> DocumentListResponse:
    """List current student's documents."""
    documents = _document_service(request).list(
        session,
        user_id=current_user.id,
    )
    return DocumentListResponse(items=[_response(document) for document in documents])


@router.post("", status_code=201)
async def create_document(
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
    category: Annotated[str, Form()],
    file: Annotated[UploadFile, File(...)],
    expires_on: Annotated[date | None, Form()] = None,
) -> DocumentResponse:
    """Upload a new document and first version."""
    document = _document_service(request).create(
        session,
        user_id=current_user.id,
        category=category,
        file_name=file.filename or "document",
        content=await file.read(),
        mime=file.content_type or "application/octet-stream",
        expires_on=expires_on,
    )
    session.commit()
    return _response(document)


@router.get("/{document_id}")
async def get_document(
    request: Request,
    document_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> DocumentResponse:
    """Get one owner-scoped document."""
    document = _document_service(request).get(
        session,
        user_id=current_user.id,
        document_id=document_id,
    )
    return _response(document)


@router.post("/{document_id}/versions", status_code=201)
async def add_document_version(
    request: Request,
    document_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
    file: Annotated[UploadFile, File(...)],
    expires_on: Annotated[date | None, Form()] = None,
) -> DocumentResponse:
    """Add a new immutable document version."""
    document = _document_service(request).add_version(
        session,
        user_id=current_user.id,
        document_id=document_id,
        file_name=file.filename or "document",
        content=await file.read(),
        mime=file.content_type or "application/octet-stream",
        expires_on=expires_on,
    )
    session.commit()
    return _response(document)


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    request: Request,
    document_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    _csrf: CSRF_DEP,
) -> None:
    """Soft-delete one owner-scoped document."""
    _document_service(request).soft_delete(
        session,
        user_id=current_user.id,
        document_id=document_id,
    )
    session.commit()


@router.get("/{document_id}/download-url")
async def document_download_url(
    request: Request,
    document_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    version_id: UUID | None = None,
) -> DownloadURLResponse:
    """Create a signed private download URL."""
    download = _document_service(request).download_url(
        session,
        user_id=current_user.id,
        document_id=document_id,
        version_id=version_id,
    )
    return DownloadURLResponse(url=download.url, expires_at=download.expires_at)


@router.get("/{document_id}/download")
async def download_document(
    request: Request,
    document_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    version_id: Annotated[UUID, Query()],
    expires_at: Annotated[datetime, Query()],
    token: Annotated[str, Query()],
) -> Response:
    """Download a private document with a signed token."""
    content, mime, file_name = _document_service(request).download(
        session,
        user_id=current_user.id,
        document_id=document_id,
        version_id=version_id,
        expires_at=expires_at,
        token=token,
    )
    return Response(
        content=content,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{file_name}"',
        },
    )
