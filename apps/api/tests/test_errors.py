"""Tests for RFC 7807 problem-details error handling."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from scholar.core.config import Settings
from scholar.core.errors import ProblemException
from scholar.main import create_app

BASE_URL = "http://localhost:8000"


class EchoPayload(BaseModel):
    name: str


def _app_with_test_routes(settings: Settings) -> FastAPI:
    app = create_app(settings)

    @app.post("/api/v1/test/echo")
    async def test_echo(payload: EchoPayload) -> dict[str, str]:
        return {"name": payload.name}

    @app.get("/api/v1/test/crash")
    async def test_crash() -> dict[str, str]:
        raise RuntimeError("super-secret-database-password leaked")

    @app.get("/api/v1/test/conflict")
    async def test_conflict() -> dict[str, str]:
        raise HTTPException(status_code=409, detail="Application version changed.")

    @app.get("/api/v1/test/rate-limited")
    async def test_rate_limited() -> dict[str, str]:
        raise ProblemException(
            429,
            "rate_limited",
            "Too many requests.",
            headers={"Retry-After": "60"},
        )

    return app


def _test_client(app: FastAPI) -> TestClient:
    return TestClient(app, base_url=BASE_URL, raise_server_exceptions=False)


def test_not_found_returns_problem_json(settings: Settings) -> None:
    app = _app_with_test_routes(settings)
    with _test_client(app) as client:
        response = client.get("/missing-resource")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body == {
        "type": "https://scholarai.example/problems/not_found",
        "title": "Not Found",
        "status": 404,
        "detail": "The requested resource was not found.",
        "instance": "/missing-resource",
        "code": "not_found",
    }
    assert "errors" not in body


def test_method_not_allowed_returns_problem_json(settings: Settings) -> None:
    app = _app_with_test_routes(settings)
    with _test_client(app) as client:
        response = client.post("/healthz")
    assert response.status_code == 405
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["code"] == "method_not_allowed"
    assert body["title"] == "Method Not Allowed"
    assert body["status"] == 405
    assert body["instance"] == "/healthz"
    assert response.headers.get("allow") == "GET"


def test_validation_error_returns_422_with_field_errors(settings: Settings) -> None:
    app = _app_with_test_routes(settings)
    with _test_client(app) as client:
        response = client.post("/api/v1/test/echo", json={})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["type"] == "https://scholarai.example/problems/validation_error"
    assert body["title"] == "Validation Error"
    assert body["status"] == 422
    assert body["detail"] == "Request validation failed."
    assert body["code"] == "validation_error"
    assert body["instance"] == "/api/v1/test/echo"
    assert body["errors"] == [
        {
            "field": "body.name",
            "code": "missing",
            "message": "Field required",
        }
    ]


def test_http_exception_detail_is_preserved_in_problem_json(settings: Settings) -> None:
    app = _app_with_test_routes(settings)
    with _test_client(app) as client:
        response = client.get("/api/v1/test/conflict")
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "conflict"
    assert body["title"] == "Conflict"
    assert body["detail"] == "Application version changed."


def test_problem_exception_headers_are_forwarded(settings: Settings) -> None:
    app = _app_with_test_routes(settings)
    with _test_client(app) as client:
        response = client.get("/api/v1/test/rate-limited")
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert response.headers["retry-after"] == "60"


def test_unexpected_error_returns_safe_500_with_request_id(settings: Settings) -> None:
    app = _app_with_test_routes(settings)
    with _test_client(app) as client:
        response = client.get("/api/v1/test/crash", headers={"X-Request-Id": "req-crash-123"})
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers["x-request-id"] == "req-crash-123"
    body = response.json()
    assert body["type"] == "https://scholarai.example/problems/internal_error"
    assert body["title"] == "Internal Server Error"
    assert body["status"] == 500
    assert body["code"] == "internal_error"
    assert body["instance"] == "/api/v1/test/crash"
    assert body["detail"] == ("An unexpected error occurred. Reference request ID: req-crash-123.")
    raw = response.text.lower()
    assert "super-secret" not in raw
    assert "runtimeerror" not in raw
    assert "traceback" not in raw
