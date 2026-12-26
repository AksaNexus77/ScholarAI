"""Tests for application factory, health probes, and middleware policy."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from scholar.core.config import Settings
from scholar.core.health import ping_redis
from scholar.main import create_app, main

BASE_URL = "http://localhost:8000"


def _client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings), base_url=BASE_URL)


def test_create_app_registers_foundation_routes(settings: Settings) -> None:
    app = create_app(settings)
    assert isinstance(app, FastAPI)
    assert app.title == "ScholarAI API"
    assert app.state.settings is settings
    paths = {getattr(route, "path", "") for route in app.routes}
    assert {"/healthz", "/readyz"} <= paths
    openapi = app.openapi()
    assert "/api/v1/health" in openapi["paths"]
    assert "/api/v1/auth/register" in openapi["paths"]
    assert "/api/v1/auth/login" in openapi["paths"]
    assert "/api/v1/auth/refresh" in openapi["paths"]
    assert "/api/v1/auth/session" in openapi["paths"]
    assert "/api/v1/auth/password-resets" in openapi["paths"]
    assert "/api/v1/auth/account" in openapi["paths"]
    assert "/api/v1/documents" in openapi["paths"]
    assert "/api/v1/documents/{document_id}/download-url" in openapi["paths"]
    assert "/api/v1/me/profile-completion" in openapi["paths"]
    assert "/healthz" not in openapi["paths"]
    assert "/readyz" not in openapi["paths"]


def test_main_runs_uvicorn_with_validated_settings(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, object] = {}

    def fake_run(app: object, *, host: str, port: int, log_config: object) -> None:
        captured.update({"app": app, "host": host, "port": port, "log_config": log_config})

    monkeypatch.setattr("uvicorn.run", fake_run)
    main()
    assert isinstance(captured["app"], FastAPI)
    assert captured["host"] == "0.0.0.0"  # noqa: S104 - asserted bind address
    assert captured["port"] == 8000
    assert captured["log_config"] is None


def test_healthz_is_liveness_only(settings: Settings) -> None:
    with _client(settings) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_versioned_health_route_is_mounted(settings: Settings) -> None:
    with _client(settings) as client:
        response = client.get("/api/v1/health")
        docs = client.get("/api/v1/docs")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert docs.status_code == 200


def test_readyz_ready_when_dependencies_are_available(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_ping_database(settings: Settings | None = None) -> bool:
        return True

    def fake_ping_redis(settings: Settings) -> bool:
        return True

    monkeypatch.setattr("scholar.core.health.ping_database", fake_ping_database)
    monkeypatch.setattr("scholar.core.health.ping_redis", fake_ping_redis)
    with _client(settings) as client:
        response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok", "redis": "ok"},
    }


@pytest.mark.parametrize(
    ("database_ok", "redis_ok", "expected_checks"),
    [
        (False, True, {"database": "unavailable", "redis": "ok"}),
        (True, False, {"database": "ok", "redis": "unavailable"}),
        (False, False, {"database": "unavailable", "redis": "unavailable"}),
    ],
)
def test_readyz_fails_closed_with_503(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    database_ok: bool,
    redis_ok: bool,
    expected_checks: dict[str, str],
) -> None:
    def fake_ping_database(settings: Settings | None = None) -> bool:
        return database_ok

    def fake_ping_redis(settings: Settings) -> bool:
        return redis_ok

    monkeypatch.setattr("scholar.core.health.ping_database", fake_ping_database)
    monkeypatch.setattr("scholar.core.health.ping_redis", fake_ping_redis)
    with _client(settings) as client:
        response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "checks": expected_checks}


def test_ping_redis_returns_false_when_unreachable(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing_from_url(*args: object, **kwargs: object) -> object:
        raise ConnectionError("redis unavailable")

    monkeypatch.setattr("scholar.core.health.redis.Redis.from_url", failing_from_url)
    assert ping_redis(settings) is False


def test_ping_redis_handles_ping_failure_and_closes_client(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    closed = {"value": False}

    class FakeClient:
        def ping(self) -> bool:
            raise ConnectionError("ping timed out")

        def close(self) -> None:
            closed["value"] = True

    def fake_from_url(*args: object, **kwargs: object) -> FakeClient:
        return FakeClient()

    monkeypatch.setattr("scholar.core.health.redis.Redis.from_url", fake_from_url)
    assert ping_redis(settings) is False
    assert closed["value"] is True


def test_ping_redis_returns_true_and_closes_client(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    closed = {"value": False}

    class FakeClient:
        def ping(self) -> bool:
            return True

        def close(self) -> None:
            closed["value"] = True

    def fake_from_url(*args: object, **kwargs: object) -> FakeClient:
        return FakeClient()

    monkeypatch.setattr("scholar.core.health.redis.Redis.from_url", fake_from_url)
    assert ping_redis(settings) is True
    assert closed["value"] is True


def test_trusted_host_middleware_rejects_unknown_host(settings: Settings) -> None:
    with _client(settings) as client:
        rejected = client.get("/healthz", headers={"host": "attacker.example"})
        accepted = client.get("/healthz")
    assert rejected.status_code == 400
    assert accepted.status_code == 200


def test_cors_allows_only_configured_web_origin(settings: Settings) -> None:
    with _client(settings) as client:
        allowed = client.options(
            "/api/v1/health",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        disallowed = client.get("/api/v1/health", headers={"Origin": "http://attacker.example"})
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert allowed.headers["access-control-allow-credentials"] == "true"
    assert "access-control-allow-origin" not in disallowed.headers


def test_request_id_header_is_propagated_or_generated(settings: Settings) -> None:
    with _client(settings) as client:
        echoed = client.get("/healthz", headers={"X-Request-Id": "client-req-123"})
        generated = client.get("/healthz", headers={"X-Request-Id": "bad request id"})
    assert echoed.headers["x-request-id"] == "client-req-123"
    generated_id = generated.headers["x-request-id"]
    assert generated_id != "bad request id"
    assert len(generated_id) == 36
    assert generated_id.count("-") == 4
