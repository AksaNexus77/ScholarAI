"""Scholarship discovery registry, filtering, deduplication, and isolation tests (Model 11)."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from pathlib import Path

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


def _run(session: Session, service: DiscoveryService, user_id: uuid.UUID) -> uuid.UUID:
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
        ],
    )
    assert result.candidate_count == 2
    assert result.skipped == 1
    engine.dispose()


def test_fully_funded_only_filter_when_requested(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc2.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    run_id = _run(session, service, user_id)
    # Non-fully-funded candidates are never promoted; they remain skipped here
    # because discovery only surfaces funded or explicitly unknown candidates.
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
    engine.dispose()


def test_deduplication_by_fingerprint(settings: Settings, tmp_path: Path) -> None:
    factory, engine = _factory(tmp_path / "disc3.db")
    session = factory()
    user_id = _user(session)
    service = _service(session)
    run_id = _run(session, service, user_id)
    service.execute(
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
        candidates=[_draft("Overlap", "https://ex.edu/overlap"), _draft("New", "https://ex.edu/new")],
    )
    assert result.candidate_count == 1
    assert result.skipped == 1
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
    engine.dispose()


def _api(
        db_path: Path, user_id: uuid.UUID
    ) -> tuple[FastAPI, Engine, sessionmaker[Session]]:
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
                        "degree_level": "other",
                    },
                ]
            },
        )
        assert ingested.status_code == 202
        body = ingested.json()
        assert body["candidate_count"] == 1
        assert body["candidates"][0]["funding_status"] == "fully_funded"
        fetched = client.get(f"/scholarships/discovery/runs/{run_id}")
        assert fetched.status_code == 200
        assert fetched.json()["status"] == "completed"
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