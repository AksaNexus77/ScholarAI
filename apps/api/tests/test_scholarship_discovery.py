"""Scholarship discovery registry, filtering, deduplication, and isolation tests (Model 11)."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from pathlib import Path
from typing import cast

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from scholar.core.config import Settings
from scholar.core.db import Base, get_db_session
from scholar.core.errors import ProblemException
from scholar.modules.identity.infrastructure.models import User
from scholar.modules.identity.public import CurrentUser, get_current_user, require_csrf
from scholar.modules.scholarships.api.discovery_router import router as discovery_router
from scholar.modules.scholarships.application.discovery_service import (
    CandidateDraft,
    DiscoveryService,
)
from scholar.modules.scholarships.application.source_adapters import (
    FixtureSourceAdapter,
    SourceFailure,
)
from scholar.modules.scholarships.infrastructure.discovery_repository import (
    DiscoveryRepository,
)


def _factory(path: Path) -> tuple[sessionmaker[Session], Engine]:
    import importlib

    importlib.import_module("scholar.modules.identity.infrastructure.models")
    importlib.import_module("scholar.modules.profiles.infrastructure.models")
    importlib.import_module("scholar.modules.documents.infrastructure.models")
    importlib.import_module("scholar.modules.scholarships.infrastructure.models")
    importlib.import_module("scholar.modules.scholarships.infrastructure.discovery_models")
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, class_=Session), engine


def _service(session: Session) -> DiscoveryService:
    return DiscoveryService(DiscoveryRepository())


def _draft(
    title: str,
    url: str,
    *,
    degree: str = "masters",
    funding: str = "unverified",
    source: str = "university",
    country: str | None = "Pakistan",
) -> CandidateDraft:
    return CandidateDraft(
        title=title,
        url=url,
        source_type=source,
        country=country,
        degree_level=degree,
        funding_status=funding,
    )


def _ensure_source(session: Session, service: DiscoveryService) -> None:
    service.register_source(
        session,
        domain="ex.edu",
        source_type="university",
        country="Pakistan",
    )


def _run(session: Session, service: DiscoveryService, user_id: uuid.UUID) -> uuid.UUID:
    _ensure_source(session, service)
    started = service.start_run(session, user_id=user_id, scope=None)
    return uuid.UUID(str(started["id"]))


def _user(session: Session, email: str = "student@example.com") -> uuid.UUID:
    user = User(email=email, password_hash="x", status="active")  # noqa: S106 - test fixture
    session.add(user)
    session.flush()
    return user.id


def test_master_only_filter_skips_other_degrees(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    run_id = _run(session, service, user_id)
    result = service.execute(
        session,
        run_id=run_id,
        user_id=user_id,
        candidates=[
            _draft("Master's A", "https://ex.edu/a"),
            _draft("Bachelor's B", "https://ex.edu/b", degree="other"),
            _draft("Unknown C", "https://ex.edu/c", degree="unknown"),
            _draft("PhD D", "https://ex.edu/d", degree="phd"),
            _draft("Diploma E", "https://ex.edu/e", degree="diploma"),
        ],
    )
    assert result.candidate_count == 1
    assert result.skipped == 4
    engine.dispose()


def test_fully_funded_only_filter_when_requested(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc2.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    run_id = _run(session, service, user_id)
    result = service.execute(
        session,
        run_id=run_id,
        user_id=user_id,
        candidates=[
            _draft("Funded", "https://ex.edu/1", funding="fully_funded"),
            _draft("Partial", "https://ex.edu/2", funding="not_fully_funded"),
        ],
    )
    assert result.candidate_count == 1
    assert result.skipped == 1
    engine.dispose()


def test_validates_official_domain_url_and_source_type(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc_validate.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    run_id = _run(session, service, user_id)
    result = service.execute(
        session,
        run_id=run_id,
        user_id=user_id,
        candidates=[
            _draft("Unregistered", "https://evil.example/x"),
            _draft("Insecure", "http://ex.edu/insecure"),
            _draft("Bad type", "https://ex.edu/type", source="blog"),
            _draft("Mismatch", "https://ex.edu/mismatch", source="government"),
            _draft("Good", "https://ex.edu/good", funding="fully_funded"),
        ],
    )
    assert result.candidate_count == 1
    assert result.failure_count == 4
    run = service.list_run(session, run_id=run_id, user_id=user_id)
    assert run is not None
    assert run["failure_count"] == 4
    failures = cast(list[dict[str, object]], run["failures"])
    reasons = {failure["reason_code"] for failure in failures}
    assert reasons == {
        "source_not_official",
        "invalid_url",
        "invalid_source_type",
        "source_type_mismatch",
    }
    engine.dispose()


def test_budget_is_enforced_and_marks_budget_exceeded(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc_budget.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    _ensure_source(session, service)
    scope = type("Scope", (), {"budget": 2})()
    started = service.start_run(session, user_id=user_id, scope=scope)
    run_id = uuid.UUID(str(started["id"]))
    result = service.execute(
        session,
        run_id=run_id,
        user_id=user_id,
        candidates=[
            _draft("One", "https://ex.edu/1"),
            _draft("Two", "https://ex.edu/2"),
            _draft("Three", "https://ex.edu/3"),
        ],
    )
    assert result.candidate_count == 2
    assert result.status == "budget_exceeded"
    run = service.list_run(session, run_id=run_id, user_id=user_id)
    assert run is not None
    assert run["error"] == "run_budget_exceeded"
    engine.dispose()


def test_execute_is_idempotent_for_terminal_runs(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc_idempotent.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    run_id = _run(session, service, user_id)
    first = service.execute(
        session,
        run_id=run_id,
        user_id=user_id,
        candidates=[_draft("Only", "https://ex.edu/only")],
    )
    second = service.execute(
        session,
        run_id=run_id,
        user_id=user_id,
        candidates=[_draft("Other", "https://ex.edu/other")],
    )
    assert first.candidate_count == second.candidate_count == 1
    assert second.skipped == 0
    run = service.list_run(session, run_id=run_id, user_id=user_id)
    assert run is not None
    candidates = cast(list[dict[str, object]], run["candidates"])
    assert len(candidates) == 1
    assert candidates[0]["title"] == "Only"
    engine.dispose()


def test_deduplication_by_fingerprint(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc3.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    run_id = _run(session, service, user_id)
    result = service.execute(
        session,
        run_id=run_id,
        user_id=user_id,
        candidates=[
            _draft("Same", "https://ex.edu/same"),
            _draft("same", "https://ex.edu/SAME"),
        ],
    )
    run = service.list_run(session, run_id=run_id, user_id=user_id)
    assert run is not None
    assert run["candidate_count"] == 1
    assert result.skipped == 1
    engine.dispose()


def test_cross_run_deduplication(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc4.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    first = _run(session, service, user_id)
    second = _run(session, service, user_id)
    service.execute(
        session,
        run_id=first,
        user_id=user_id,
        candidates=[_draft("Overlap", "https://ex.edu/overlap")],
    )
    result = service.execute(
        session,
        run_id=second,
        user_id=user_id,
        candidates=[
            _draft("Overlap", "https://ex.edu/overlap"),
            _draft("New", "https://ex.edu/new"),
        ],
    )
    assert result.candidate_count == 1
    assert result.skipped == 1
    engine.dispose()


def test_provenance_and_last_verified_timestamps_are_persisted(
    settings: Settings, tmp_path: Path
) -> None:
    factory, engine = _factory(tmp_path / "disc_provenance.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    run_id = _run(session, service, user_id)
    service.execute(
        session,
        run_id=run_id,
        user_id=user_id,
        candidates=[_draft("Provenance", "https://ex.edu/prov")],
    )
    run = service.list_run(session, run_id=run_id, user_id=user_id)
    assert run is not None
    candidates = cast(list[dict[str, object]], run["candidates"])
    candidate = candidates[0]
    provenance = cast(dict[str, object], candidate["provenance"])
    assert provenance["adapter"] == "ingest"
    assert provenance["source_domain"] == "ex.edu"
    assert provenance["source_id"]
    assert provenance["retrieved_at"]
    assert provenance["source_last_verified_at"]
    assert candidate["last_verified_at"] is None
    sources = service.list_sources(session)
    assert sources[0]["last_verified_at"] is not None
    engine.dispose()


def test_fixture_adapter_reports_failures_and_candidates(
    settings: Settings, tmp_path: Path
) -> None:
    factory, engine = _factory(tmp_path / "disc_adapter.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    run_id = _run(session, service, user_id)
    adapter = FixtureSourceAdapter(
        [_draft("Adapter Candidate", "https://ex.edu/adapter")],
        [SourceFailure(reason_code="fetch_failed", message="timeout", url="https://ex.edu/x")],
    )
    result = service.run_adapter(session, run_id=run_id, adapter=adapter)
    assert result.candidate_count == 1
    assert result.failure_count == 1
    run = service.list_run(session, run_id=run_id, user_id=user_id)
    assert run is not None
    candidates = cast(list[dict[str, object]], run["candidates"])
    assert cast(dict[str, object], candidates[0]["provenance"])["adapter"] == "fixture"
    failures = cast(list[dict[str, object]], run["failures"])
    assert failures[0]["reason_code"] == "fetch_failed"
    engine.dispose()


def test_user_runs_total_count_and_pagination(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc_runs.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    for _ in range(3):
        _run(session, service, user_id)
    items, total = service.list_runs(session, user_id=user_id, offset=0, limit=2)
    assert total == 3
    assert len(items) == 2
    engine.dispose()


def test_invalid_source_domain_rejected(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc_source.db")
    session = factory()
    service = _service(session)
    with pytest.raises(ProblemException) as exc_info:
        service.register_source(session, domain="https://ex.edu/path", source_type="university")
    assert exc_info.value.status == 422
    engine.dispose()


def test_start_run_dispatches_and_survives_dispatch_failure(
    settings: Settings, tmp_path: Path
) -> None:
    factory, engine = _factory(tmp_path / "disc_dispatch.db")
    session = factory()
    user_id = _user(session)
    calls: list[tuple[uuid.UUID, uuid.UUID, int]] = []

    def dispatch(run_id: uuid.UUID, uid: uuid.UUID, budget: int) -> None:
        calls.append((run_id, uid, budget))

    service = DiscoveryService(DiscoveryRepository(), dispatcher=dispatch)
    started = service.start_run(session, user_id=user_id, scope=None)
    assert started["status"] == "queued"
    assert calls == [(uuid.UUID(str(started["id"])), user_id, 25)]

    def failing(_run_id: uuid.UUID, _uid: uuid.UUID, _budget: int) -> None:
        raise RuntimeError("broker down")

    failing_service = DiscoveryService(DiscoveryRepository(), dispatcher=failing)
    queued = failing_service.start_run(session, user_id=user_id, scope=None)
    assert queued["status"] == "queued"
    assert queued["id"]
    engine.dispose()


def test_run_isolation_between_users(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc5.db")
    session = factory()
    owner = _user(session, "owner@example.com")
    other = _user(session, "other@example.com")
    service = _service(session)
    run_id = _run(session, service, owner)
    assert service.list_run(session, run_id=run_id, user_id=other) is None
    engine.dispose()


def test_register_and_list_sources(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc6.db")
    session = factory()
    _user(session)
    service = _service(session)
    service.register_source(
        session, domain="edu.example.gov", source_type="government", country="Pakistan"
    )
    service.register_source(
        session, domain="edu.example.gov", source_type="government", country="Pakistan"
    )
    sources = service.list_sources(session)
    assert len(sources) == 1
    assert sources[0]["domain"] == "edu.example.gov"
    assert sources[0]["last_verified_at"] is not None
    engine.dispose()


def test_list_run_honors_limit_for_candidates(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc_limit.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    run_id = _run(session, service, user_id)
    service.execute(
        session,
        run_id=run_id,
        user_id=user_id,
        candidates=[
            _draft("One", "https://ex.edu/limit-1"),
            _draft("Two", "https://ex.edu/limit-2"),
            _draft("Three", "https://ex.edu/limit-3"),
        ],
    )
    full = service.list_run(session, run_id=run_id, user_id=user_id)
    limited = service.list_run(session, run_id=run_id, user_id=user_id, limit=2)
    assert full is not None and limited is not None
    assert full["candidate_count"] == 3
    assert len(cast(list[dict[str, object]], full["candidates"])) == 3
    assert len(cast(list[dict[str, object]], limited["candidates"])) == 2
    engine.dispose()


def test_discovery_router_is_mounted_in_api_v1() -> None:
    from scholar.api.v1.router import router as v1_router

    app = FastAPI()
    app.include_router(v1_router, prefix="/api/v1")
    paths = set(app.openapi()["paths"])
    assert "/api/v1/scholarships/discovery/runs" in paths
    assert "/api/v1/scholarships/discovery/sources" in paths


def _api(db_path: Path, user_id: uuid.UUID) -> tuple[FastAPI, Engine, sessionmaker[Session]]:
    """Build an isolated app with an injected session and current user."""
    factory, engine = _factory(db_path)
    app = FastAPI()
    app.include_router(discovery_router, prefix="/scholarships")

    @app.exception_handler(ProblemException)
    async def _problem(request: Request, exc: ProblemException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content={"code": exc.code, "detail": exc.detail},
        )

    service = DiscoveryService(DiscoveryRepository())
    with factory() as setup_session:
        _ensure_source(setup_session, service)
    app.state.discovery_service = service

    def override_session() -> Generator[Session]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=user_id, email="student@example.com", roles=("student",)
    )
    app.dependency_overrides[require_csrf] = lambda: None
    return app, engine, factory


def test_api_start_ingest_and_read(tmp_path: Path) -> None:
    owner = uuid.uuid4()
    app, engine, _ = _api(tmp_path / "api1.db", owner)
    with TestClient(app) as client:
        started = client.post("/scholarships/discovery/runs", json={})
        assert started.status_code == 202
        run_id = started.json()["id"]
        ingested = client.post(
            f"/scholarships/discovery/runs/{run_id}/candidates",
            json={
                "candidates": [
                    {
                        "title": "Fully Funded Master's",
                        "url": "https://ex.edu/fm",
                        "source_type": "university",
                        "country": "Pakistan",
                        "degree_level": "masters",
                        "funding_status": "fully_funded",
                    },
                    {
                        "title": "Bachelor's",
                        "url": "https://ex.edu/bach",
                        "source_type": "university",
                        "degree_level": "other",
                    },
                ]
            },
        )
        assert ingested.status_code == 202
        body = ingested.json()
        assert body["candidate_count"] == 1
        assert body["skipped_count"] == 1
        assert body["candidates"][0]["funding_status"] == "fully_funded"
        assert body["candidates"][0]["provenance"]["adapter"] == "ingest"
        fetched = client.get(f"/scholarships/discovery/runs/{run_id}")
        assert fetched.status_code == 200
        assert fetched.json()["status"] == "completed"
    engine.dispose()


def test_api_records_ingestion_failure(tmp_path: Path) -> None:
    owner = uuid.uuid4()
    app, engine, _ = _api(tmp_path / "api_failure.db", owner)
    with TestClient(app) as client:
        started = client.post("/scholarships/discovery/runs", json={})
        run_id = started.json()["id"]
        ingested = client.post(
            f"/scholarships/discovery/runs/{run_id}/candidates",
            json={
                "candidates": [
                    {
                        "title": "Unofficial",
                        "url": "https://not-official.example/x",
                        "source_type": "university",
                        "degree_level": "masters",
                    }
                ]
            },
        )
        assert ingested.status_code == 202
        body = ingested.json()
        assert body["candidate_count"] == 0
        assert body["failure_count"] == 1
        assert body["failures"][0]["reason_code"] == "source_not_official"
    engine.dispose()


def test_api_other_user_cannot_read_run(tmp_path: Path) -> None:
    owner = uuid.uuid4()
    other = uuid.uuid4()
    app, engine, _ = _api(tmp_path / "api2.db", owner)
    with TestClient(app) as client:
        started = client.post("/scholarships/discovery/runs", json={})
        run_id = started.json()["id"]
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            id=other, email="other@example.com", roles=("student",)
        )
        denied = client.get(f"/scholarships/discovery/runs/{run_id}")
        assert denied.status_code == 404
    engine.dispose()


def test_api_unauthenticated_rejected(tmp_path: Path) -> None:
    app, engine, _ = _api(tmp_path / "api3.db", uuid.uuid4())
    with TestClient(app) as client:
        # Remove the auth override to exercise the real dependency.
        app.dependency_overrides.pop(get_current_user)
        response = client.get("/scholarships/discovery/runs")
        assert response.status_code == 401
    engine.dispose()


def test_api_validation_rejects_unknown_status_and_bad_ingest(tmp_path: Path) -> None:
    owner = uuid.uuid4()
    app, engine, _ = _api(tmp_path / "api4.db", owner)
    with TestClient(app) as client:
        started = client.post("/scholarships/discovery/runs", json={})
        run_id = started.json()["id"]
        bad = client.post(
            f"/scholarships/discovery/runs/{run_id}/candidates",
            json={"candidates": []},
        )
        assert bad.status_code == 422
        bad_url = client.post(
            f"/scholarships/discovery/runs/{run_id}/candidates",
            json={"candidates": [{"title": "x", "url": "bad"}]},
        )
        assert bad_url.status_code == 422
    engine.dispose()
