"""ScholarAI FastAPI application factory and entry point.

Provides the ``create_app()`` factory used by the CLI entry point and tests.
Binds configuration, structured logging, restricted CORS/trusted hosts,
RFC 7807 problem-details error handling, request correlation, health probes,
and the versioned ``/api/v1`` router.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http import HTTPStatus
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from scholar.core.config import Settings, load_settings
from scholar.core.db import close_db, init_db
from scholar.core.errors import ProblemException
from scholar.core.health import check_readiness
from scholar.core.logging import (
    bind_request_id,
    configure_logging,
    log_exception,
    reset_request_id,
)
from scholar.modules.ai.application.providers import build_provider
from scholar.modules.documents.application.service import DocumentService
from scholar.modules.documents.infrastructure.repository import DocumentRepository
from scholar.modules.documents.infrastructure.storage import LocalDocumentStorage
from scholar.modules.identity.application.service import AuthService
from scholar.modules.identity.infrastructure.email import SMTPEmailProvider
from scholar.modules.identity.infrastructure.passwords import Argon2PasswordHasher
from scholar.modules.identity.infrastructure.rate_limit import RedisRateLimiter
from scholar.modules.identity.infrastructure.repository import IdentityRepository
from scholar.modules.profiles.application.academic_service import AcademicRecordService
from scholar.modules.profiles.application.completion_service import CompletionService
from scholar.modules.profiles.application.fields_service import AcademicFieldService
from scholar.modules.profiles.application.language_service import (
    LanguageQualificationService,
)
from scholar.modules.profiles.application.professional_service import (
    ProfessionalRecordService,
)
from scholar.modules.profiles.application.service import ProfileService
from scholar.modules.profiles.infrastructure.academic_repository import (
    AcademicRecordRepository,
)
from scholar.modules.profiles.infrastructure.completion_repository import (
    CompletionRepository,
)
from scholar.modules.profiles.infrastructure.field_repository import (
    AcademicFieldRepository,
)
from scholar.modules.profiles.infrastructure.language_repository import (
    LanguageQualificationRepository,
)
from scholar.modules.profiles.infrastructure.professional_repository import (
    ProfessionalRecordRepository,
)
from scholar.modules.profiles.infrastructure.repository import ProfileRepository
from scholar.modules.scholarships.application.discovery_service import DiscoveryService
from scholar.modules.scholarships.infrastructure.discovery_repository import (
    DiscoveryRepository,
)

logger = logging.getLogger("scholarai.main")

PROBLEM_JSON = "application/problem+json"
_PROBLEM_TYPE_BASE = "https://scholarai.example/problems"
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_STATUS_CODES: dict[int, str] = {
    400: "bad_request",
    401: "unauthenticated",
    403: "unauthorized",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "file_too_large",
    415: "unsupported_media_type",
    422: "validation_error",
    429: "rate_limited",
    500: "internal_error",
    503: "unavailable",
}


def _code_for_status(status: int) -> str:
    """Map an HTTP status code to the stable machine-readable ``code``."""
    return _STATUS_CODES.get(status, "unknown")


def _title_for_status(status: int) -> str:
    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return "Error"


def _problem_response(
    request: Request,
    *,
    status: int,
    code: str,
    title: str,
    detail: str,
    errors: list[dict[str, str]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"{_PROBLEM_TYPE_BASE}/{code}",
        "title": title,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "code": code,
    }
    if errors is not None:
        body["errors"] = errors
    return JSONResponse(
        status_code=status,
        content=body,
        media_type=PROBLEM_JSON,
        headers=headers,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application.

    Args:
        settings: Optional validated settings; loaded from the environment
            via :func:`load_settings` when omitted.
    """
    if settings is None:
        settings = load_settings()

    configure_logging(settings, role="api")

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        init_db(settings)
        logger.info(
            "api.starting",
            extra={"service": "api", "environment": settings.scholar_env},
        )
        try:
            yield
        finally:
            close_db()
            logger.info("api.stopped", extra={"service": "api"})

    app = FastAPI(
        title="ScholarAI API",
        description="ScholarAI modular-monolith backend foundation.",
        version="0.1.0",
        docs_url="/api/v1/docs",
        redoc_url="/api/v1/redoc",
        openapi_url="/api/v1/openapi.json",
        lifespan=_lifespan,
    )
    app.state.settings = settings
    app.state.auth_service = AuthService(
        settings,
        IdentityRepository(),
        Argon2PasswordHasher(),
        SMTPEmailProvider(settings),
        RedisRateLimiter(settings),
    )
    app.state.ai_provider = build_provider(settings)
    app.state.profile_service = ProfileService(ProfileRepository())
    app.state.document_service = DocumentService(
        settings,
        DocumentRepository(),
        LocalDocumentStorage(settings),
    )
    app.state.field_service = AcademicFieldService(AcademicFieldRepository())
    app.state.academic_service = AcademicRecordService(AcademicRecordRepository())
    app.state.professional_service = ProfessionalRecordService(ProfessionalRecordRepository())
    app.state.language_service = LanguageQualificationService(LanguageQualificationRepository())
    app.state.completion_service = CompletionService(CompletionRepository())

    def _dispatch_discovery_run(run_id: uuid.UUID, user_id: uuid.UUID, budget: int) -> None:
        from workers.celery_app import celery_app
        from workers.envelope import JobEnvelope
        from workers.tasks.research import DISCOVERY_TASK_NAME

        envelope = JobEnvelope(
            workflow_id=f"discovery-{run_id}",
            task_id=f"discovery-{run_id}",
            user_id=str(user_id),
            idempotency_key=f"discovery-{run_id}",
            input={"run_id": str(run_id), "budget": budget},
        )
        celery_app.send_task(DISCOVERY_TASK_NAME, args=[envelope.model_dump()], queue="research")

    app.state.discovery_service = DiscoveryService(
        DiscoveryRepository(), dispatcher=_dispatch_discovery_run
    )

    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(part) for part in error["loc"]),
                "code": str(error["type"]),
                "message": str(error["msg"]),
            }
            for error in exc.errors()
        ]
        return _problem_response(
            request,
            status=422,
            code="validation_error",
            title="Validation Error",
            detail="Request validation failed.",
            errors=errors,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        detail = (
            exc.detail if isinstance(exc.detail, str) else "The request could not be completed."
        )
        if exc.status_code == 404 and detail in {"Not Found", ""}:
            detail = "The requested resource was not found."
        headers = dict(exc.headers) if exc.headers else None
        return _problem_response(
            request,
            status=exc.status_code,
            code=_code_for_status(exc.status_code),
            title=_title_for_status(exc.status_code),
            detail=detail,
            headers=headers,
        )

    @app.exception_handler(ProblemException)
    async def _problem_exception_handler(request: Request, exc: ProblemException) -> JSONResponse:
        return _problem_response(
            request,
            status=exc.status,
            code=exc.code,
            title=_title_for_status(exc.status),
            detail=exc.detail,
            errors=exc.errors,
            headers=exc.headers,
        )

    # Correlation runs outermost so even rejected hosts and errors carry an ID.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-Id"],
        expose_headers=["X-Request-Id", "Retry-After"],
        max_age=600,
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=list(settings.trusted_hosts),
    )

    @app.middleware("http")
    async def _correlation_id_middleware(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        incoming = request.headers.get("X-Request-Id", "")
        request_id = incoming if _REQUEST_ID_PATTERN.fullmatch(incoming) else str(uuid.uuid4())
        token = bind_request_id(request_id)
        try:
            try:
                response = await call_next(request)
            except Exception as exc:
                log_exception(
                    logger,
                    exc,
                    event="api.unhandled_exception",
                    method=request.method,
                    path=request.url.path,
                )
                response = _problem_response(
                    request,
                    status=500,
                    code="internal_error",
                    title="Internal Server Error",
                    detail=(f"An unexpected error occurred. Reference request ID: {request_id}."),
                )
            response.headers["X-Request-Id"] = request_id
            return response
        finally:
            reset_request_id(token)

    @app.get("/healthz", include_in_schema=False)
    async def _healthz() -> JSONResponse:
        """Process liveness probe; deliberately does not touch dependencies."""
        return JSONResponse(status_code=200, content={"status": "healthy"})

    @app.get("/readyz", include_in_schema=False)
    async def _readyz() -> JSONResponse:
        """Readiness probe: requires PostgreSQL and Redis to answer."""
        checks = check_readiness(settings)
        ready = all(result == "ok" for result in checks.values())
        if not ready:
            logger.warning("api.not_ready", extra={"checks": checks})
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "checks": checks},
            )
        return JSONResponse(status_code=200, content={"status": "ready", "checks": checks})

    from scholar.api.v1.router import router as v1_router

    app.include_router(v1_router, prefix="/api/v1")

    logger.info(
        "api.created",
        extra={"service": "api", "environment": settings.scholar_env},
    )
    return app


def main() -> None:
    """Run the API with Uvicorn using validated settings."""
    settings = load_settings()
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",  # noqa: S104 - containers must listen on all interfaces
        port=settings.api_port,
        log_config=None,
    )


if __name__ == "__main__":
    main()
