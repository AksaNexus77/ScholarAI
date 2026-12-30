"""Tests for job envelopes, retry/failure policy, lifecycle logs, and signals."""

from __future__ import annotations

import io
import json
import logging
from pathlib import Path
from typing import Any, cast

import pytest
from celery import Celery
from celery.exceptions import Retry
from pydantic import ValidationError

from scholar.core.config import Settings
from scholar.core.logging import configure_logging
from workers.base import (
    PermanentTaskError,
    ScholarTask,
    TransientTaskError,
    backoff_seconds,
    is_submit_task,
    plan_failure,
)
from workers.envelope import JobEnvelope, JobStatus, parse_envelope

ENVELOPE = JobEnvelope(
    workflow_id="workflow-1",
    task_id="task-1",
    user_id="user-1",
    idempotency_key="idem-1",
    input={"password": "do-not-log-this"},
)


def _task(name: str) -> ScholarTask:
    app = Celery("test-worker")

    @app.task(bind=True, base=ScholarTask, name=name)
    def sample(self: ScholarTask, payload: object = None) -> object:
        return self.run_envelope(payload, lambda envelope: {"task_id": envelope.task_id})

    raw: Any = sample
    task = raw._get_current_object()
    assert isinstance(task, ScholarTask)
    return task


def _failing_task(name: str, exc: Exception) -> ScholarTask:
    app = Celery("test-worker")

    @app.task(bind=True, base=ScholarTask, name=name)
    def sample(self: ScholarTask, payload: object = None) -> object:
        def fail(_envelope: JobEnvelope) -> dict[str, Any]:
            raise exc

        return self.run_envelope(payload, fail)

    raw: Any = sample
    task = raw._get_current_object()
    assert isinstance(task, ScholarTask)
    return task


def _json_log_lines(buffer: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in buffer.getvalue().splitlines() if line.strip()]


def test_parse_envelope_accepts_mapping_and_json_and_rejects_invalid() -> None:
    payload = ENVELOPE.model_dump()
    assert parse_envelope(payload) == ENVELOPE
    assert parse_envelope(json.dumps(payload)) == ENVELOPE
    assert parse_envelope(json.dumps(payload).encode()) == ENVELOPE

    with pytest.raises(ValueError, match="valid JSON"):
        parse_envelope("{not-json")
    with pytest.raises(ValueError, match="JSON object"):
        parse_envelope("[]")
    with pytest.raises(ValidationError):
        parse_envelope({"workflow_id": "w", "task_id": "t"})
    with pytest.raises(ValidationError):
        parse_envelope({**payload, "unexpected": "field"})
    with pytest.raises(ValidationError):
        parse_envelope({**payload, "schema_version": 2})
    with pytest.raises(ValidationError):
        parse_envelope({**payload, "idempotency_key": ""})

    with pytest.raises(ValidationError):
        JobEnvelope.model_validate({**payload, "idempotency_key": ""})


def test_envelope_is_frozen() -> None:
    with pytest.raises(ValidationError):
        ENVELOPE.workflow_id = "other"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("retry_number", "expected"),
    [(0, 2.0), (1, 2.0), (2, 4.0), (3, 8.0), (10, 60.0)],
)
def test_backoff_is_bounded_exponential_with_jitter(retry_number: int, expected: float) -> None:
    assert backoff_seconds(retry_number, rng=lambda: 0.0) == expected
    assert backoff_seconds(retry_number, rng=lambda: 1.0) == min(60.0, expected * 1.25)


@pytest.mark.parametrize(
    ("task_name", "expected"),
    [
        ("workers.tasks.applications.submit", True),
        ("workers.tasks.applications.submit_application", True),
        ("workers.tasks.submit_application", True),
        ("applications.submit", True),
        ("workers.tasks.applications.submission_readback", False),
        ("workers.tasks.research.submit_claims_check", True),
        ("workers.tasks.research.fetch", False),
    ],
)
def test_is_submit_task_matches_submit_segments(task_name: str, expected: bool) -> None:
    assert is_submit_task(task_name) is expected


def test_plan_failure_retries_only_transient_errors_with_retry_budget() -> None:
    transient = plan_failure(
        "workers.tasks.research.fetch",
        TransientTaskError("timeout"),
        retry_count=0,
        rng=lambda: 0.0,
    )
    assert transient.retry is True
    assert transient.reason == "transient_error"
    assert transient.countdown == 2.0

    second = plan_failure(
        "workers.tasks.research.fetch",
        TransientTaskError("timeout"),
        retry_count=1,
        rng=lambda: 1.0,
    )
    assert second.retry is True
    assert second.countdown == 5.0

    exhausted = plan_failure(
        "workers.tasks.research.fetch",
        TransientTaskError("timeout"),
        retry_count=3,
    )
    assert exhausted.retry is False
    assert exhausted.reason == "retry_exhausted"

    permanent = plan_failure(
        "workers.tasks.research.fetch",
        PermanentTaskError("invalid policy"),
        retry_count=0,
    )
    assert permanent.retry is False
    assert permanent.reason == "permanent_error"

    non_transient = plan_failure(
        "workers.tasks.research.fetch",
        RuntimeError("unexpected"),
        retry_count=0,
    )
    assert non_transient.retry is False
    assert non_transient.reason == "non_transient_error"


def test_plan_failure_never_retries_submit_tasks() -> None:
    for task_name in (
        "workers.tasks.applications.submit",
        "workers.tasks.applications.submit_application",
    ):
        plan = plan_failure(task_name, TransientTaskError("timeout"), retry_count=0)
        assert plan.retry is False
        assert plan.reason == "submit_never_retried"


def test_run_envelope_returns_handler_result(settings: Settings) -> None:
    buffer = io.StringIO()
    configure_logging(settings, role="worker", stream=buffer)
    task = _task("workers.tasks.research.sample")

    result = task.run_envelope(ENVELOPE.model_dump(), lambda envelope: {"id": envelope.task_id})

    assert result == {"id": "task-1"}
    lines = _json_log_lines(buffer)
    events = [line["event"] for line in lines]
    assert events == ["task.started", "task.succeeded"]
    assert all(line["service"] == "worker" for line in lines if line.get("event"))
    assert all(line["request_id"] == "task-1" for line in lines if line.get("request_id"))
    assert all(line["status"] in {"running", "succeeded"} for line in lines if "status" in line)
    assert "do-not-log-this" not in buffer.getvalue()
    assert ENVELOPE.idempotency_key in buffer.getvalue()


def test_transient_failure_schedules_bounded_retry(settings: Settings) -> None:
    buffer = io.StringIO()
    configure_logging(settings, role="worker", stream=buffer)
    task = _failing_task("workers.tasks.research.flaky", TransientTaskError("provider timeout"))
    task.push_request(called_directly=False, is_eager=True, retries=0, id="id-1")
    try:
        with pytest.raises(Retry) as exc_info:
            task.run(ENVELOPE.model_dump())
    finally:
        task.pop_request()

    assert isinstance(exc_info.value.when, (int, float))
    assert 2.0 <= exc_info.value.when <= 2.5
    retry_log = next(
        line for line in _json_log_lines(buffer) if line["event"] == "task.retry_scheduled"
    )
    assert retry_log["status"] == JobStatus.RETRY_SCHEDULED.value
    assert retry_log["attempt"] == 1
    assert retry_log["reason"] == "transient_error"
    assert retry_log["error_class"] == "TransientTaskError"
    assert "provider timeout" not in buffer.getvalue()


def test_exhausted_transient_failure_dead_letters(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    task = _failing_task("workers.tasks.research.exhausted", TransientTaskError("still down"))
    task.push_request(called_directly=False, is_eager=True, retries=3, id="id-2")
    try:
        with caplog.at_level(logging.ERROR), pytest.raises(TransientTaskError):
            task.run(ENVELOPE.model_dump())
    finally:
        task.pop_request()

    dead = next(record for record in caplog.records if record.getMessage() == "task.dead_lettered")
    assert dead.__dict__["status"] == JobStatus.DEAD_LETTERED.value
    assert dead.__dict__["reason"] == "retry_exhausted"
    assert dead.__dict__["dead_letter"] is True
    assert dead.__dict__["workflow_id"] == "workflow-1"
    assert dead.__dict__["task_id"] == "task-1"
    assert dead.__dict__["idempotency_key"] == "idem-1"


@pytest.mark.parametrize(
    ("exc", "reason"),
    [
        (PermanentTaskError("policy denied"), "permanent_error"),
        (RuntimeError("unexpected"), "non_transient_error"),
    ],
)
def test_permanent_and_non_transient_failures_fail_fast(
    exc: Exception, reason: str, caplog: pytest.LogCaptureFixture
) -> None:
    task = _failing_task("workers.tasks.research.fail", exc)
    with caplog.at_level(logging.ERROR), pytest.raises(type(exc)):
        task.run(ENVELOPE.model_dump())

    dead = next(record for record in caplog.records if record.getMessage() == "task.dead_lettered")
    assert dead.__dict__["reason"] == reason
    assert dead.__dict__["dead_letter"] is True
    assert not any(record.getMessage() == "task.retry_scheduled" for record in caplog.records)


def test_submit_task_never_retries_even_transient_error(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    task = _failing_task(
        "workers.tasks.applications.submit_application", TransientTaskError("lost response")
    )
    task.push_request(called_directly=False, is_eager=True, retries=0, id="id-3")
    try:
        with caplog.at_level(logging.ERROR), pytest.raises(TransientTaskError):
            task.run(ENVELOPE.model_dump())
    finally:
        task.pop_request()

    dead = next(record for record in caplog.records if record.getMessage() == "task.dead_lettered")
    assert dead.__dict__["reason"] == "submit_never_retried"
    assert dead.__dict__["dead_letter"] is True
    assert not any(record.getMessage() == "task.retry_scheduled" for record in caplog.records)


def test_invalid_envelope_is_redacted_and_dead_lettered(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    buffer = io.StringIO()
    configure_logging(settings, role="worker", stream=buffer)
    task = _task("workers.tasks.research.invalid")

    with caplog.at_level(logging.ERROR), pytest.raises(PermanentTaskError):
        task.run({"password": "secret-value"})

    dead = next(record for record in caplog.records if record.getMessage() == "task.dead_lettered")
    assert dead.__dict__["reason"] == "invalid_envelope"
    assert dead.__dict__["dead_letter"] is True
    assert "secret-value" not in buffer.getvalue()
    assert "do-not-log-this" not in buffer.getvalue()
    parsed = _json_log_lines(buffer)
    assert any(line["event"] == "task.dead_lettered" for line in parsed)


def test_research_task_is_registered_routed_and_scheduled(settings: Settings) -> None:
    from workers.celery_app import TASK_MODULES, TASK_ROUTES, create_celery_app
    from workers.envelope import parse_envelope
    from workers.schedules import BEAT_SCHEDULE
    from workers.tasks.research import DISCOVERY_TASK_NAME

    assert "workers.tasks.research" in TASK_MODULES
    assert TASK_ROUTES["workers.tasks.research.*"] == {"queue": "research"}
    assert "discovery-refresh" in BEAT_SCHEDULE
    assert BEAT_SCHEDULE["discovery-refresh"]["task"] == DISCOVERY_TASK_NAME
    payloads = cast(list[dict[str, Any]], BEAT_SCHEDULE["discovery-refresh"]["args"])
    for payload in payloads:
        assert parse_envelope(payload)
    app = create_celery_app(settings, configure_logs=False)
    app.loader.import_default_modules()
    app.finalize()
    assert DISCOVERY_TASK_NAME in app.tasks


def test_discovery_task_executes_fixture_run(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import importlib
    import uuid

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session, sessionmaker

    from scholar.core.db import Base
    from scholar.modules.identity.infrastructure.models import User
    from scholar.modules.scholarships.infrastructure.discovery_models import (
        DiscoveryRun,
        OfficialSource,
    )
    from workers.celery_app import create_celery_app
    from workers.envelope import JobEnvelope
    from workers.tasks import research
    from workers.tasks.research import DISCOVERY_TASK_NAME

    for module_name in (
        "identity",
        "profiles",
        "documents",
        "scholarships",
        "assessment",
        "applications",
        "browser",
        "notifications",
        "ai",
        "audit",
        "admin",
    ):
        importlib.import_module(f"scholar.modules.{module_name}.infrastructure.models")
    importlib.import_module("scholar.modules.scholarships.infrastructure.discovery_models")

    engine = create_engine(f"sqlite:///{tmp_path / 'research.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, class_=Session)
    with factory() as session:
        user = User(email="research@example.com", password_hash="x", status="active")  # noqa: S106
        session.add(user)
        session.flush()
        session.add(
            OfficialSource(
                domain="ex.edu",
                source_type="university",
                country="Pakistan",
                is_official=True,
            )
        )
        run = DiscoveryRun(user_id=user.id, status="queued", budget=5)
        session.add(run)
        session.commit()
        run_id = str(run.id)

    monkeypatch.setattr(research, "get_session_factory", lambda: factory)
    app = create_celery_app(settings, configure_logs=False)
    app.loader.import_default_modules()
    app.finalize()
    task = app.tasks[DISCOVERY_TASK_NAME]

    envelope = JobEnvelope(
        workflow_id="wf",
        task_id="task-discovery",
        idempotency_key="idem-discovery",
        input={
            "run_id": run_id,
            "fixture_candidates": [
                {
                    "title": "Fixture Master's",
                    "url": "https://ex.edu/fixture",
                    "source_type": "university",
                    "country": "Pakistan",
                    "degree_level": "masters",
                    "funding_status": "fully_funded",
                }
            ],
        },
    )
    result = task.run(envelope.model_dump())
    assert result["status"] == "succeeded"
    assert result["candidate_count"] == 1
    with factory() as session:
        stored = session.get(DiscoveryRun, uuid.UUID(run_id))
        assert stored is not None
        assert stored.status == "completed"
        assert stored.candidate_count == 1
    engine.dispose()


def test_deadline_reminder_schedule_uses_valid_envelope() -> None:
    from workers.envelope import parse_envelope
    from workers.schedules import BEAT_SCHEDULE
    from workers.tasks.notifications import (
        DEFAULT_WINDOW_DAYS,
        scheduled_deadline_reminder_envelope,
    )

    payloads = cast(list[dict[str, Any]], BEAT_SCHEDULE["deadline-reminders"]["args"])
    assert payloads == [scheduled_deadline_reminder_envelope()]
    for payload in payloads:
        envelope = parse_envelope(payload)
        assert envelope.input["window_days"] == DEFAULT_WINDOW_DAYS


def test_deadline_reminders_query_upcoming_deadlines_idempotently(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import importlib
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session, sessionmaker

    from scholar.core.db import Base
    from scholar.modules.applications.infrastructure.models import Application
    from scholar.modules.identity.infrastructure.models import User
    from scholar.modules.notifications.infrastructure.models import (
        Notification,
        NotificationPreference,
    )
    from scholar.modules.scholarships.infrastructure.models import (
        Scholarship,
        ScholarshipCycle,
    )
    from workers.celery_app import create_celery_app
    from workers.envelope import JobEnvelope
    from workers.tasks import notifications
    from workers.tasks.notifications import REMIND_TASK_NAME

    for module_name in (
        "identity",
        "profiles",
        "documents",
        "scholarships",
        "assessment",
        "applications",
        "browser",
        "notifications",
        "ai",
        "audit",
        "admin",
    ):
        importlib.import_module(f"scholar.modules.{module_name}.infrastructure.models")

    engine = create_engine(f"sqlite:///{tmp_path / 'reminders.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, class_=Session)
    now = datetime.now(UTC)
    with factory() as session:
        user = User(email="remind@example.com", password_hash="x", status="active")  # noqa: S106
        muted = User(email="muted@example.com", password_hash="x", status="active")  # noqa: S106
        session.add_all([user, muted])
        scholarship = Scholarship(
            name="Reminder Fixture",
            organisation="Fixture Org",
            country="PK",
            official_url="https://ex.edu/scholarship",
        )
        session.add(scholarship)
        session.flush()
        upcoming = ScholarshipCycle(
            scholarship_id=scholarship.id,
            intake="2027",
            deadline_at=now + timedelta(days=3),
            timezone="UTC",
        )
        far = ScholarshipCycle(
            scholarship_id=scholarship.id,
            intake="2028",
            deadline_at=now + timedelta(days=40),
            timezone="UTC",
        )
        session.add_all([upcoming, far])
        session.flush()
        session.add_all(
            [
                Application(user_id=user.id, cycle_id=upcoming.id),
                Application(user_id=muted.id, cycle_id=upcoming.id),
                NotificationPreference(
                    user_id=muted.id, in_app_enabled=True, deadline_reminders=False
                ),
            ]
        )
        session.commit()
        upcoming_id = str(upcoming.id)
        user_id = user.id
        muted_id = muted.id

    monkeypatch.setattr(notifications, "get_session_factory", lambda: factory)
    app = create_celery_app(settings, configure_logs=False)
    app.loader.import_default_modules()
    app.finalize()
    task = app.tasks[REMIND_TASK_NAME]

    first = task.run()
    assert first["status"] == "succeeded"
    assert first["created"] == 1
    assert first["deduplicated"] == 0
    assert first["suppressed"] == 1

    second = task.run()
    assert second["created"] == 0
    assert second["deduplicated"] == 1
    assert second["suppressed"] == 1

    with factory() as session:
        rows = list(session.scalars(select(Notification)))
        assert len(rows) == 1
        assert rows[0].user_id == user_id
        assert rows[0].user_id != muted_id
        assert rows[0].kind == "deadline_upcoming"
        assert rows[0].ref["cycle_id"] == upcoming_id

    invalid = JobEnvelope(
        workflow_id="wf",
        task_id="bad-window",
        idempotency_key="bad-window",
        input={"window_days": 0},
    )
    with pytest.raises(PermanentTaskError):
        task.run(invalid.model_dump())
    engine.dispose()


def test_worker_shutdown_hook_is_idempotent_and_closes_db(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    from celery.signals import worker_shutdown

    from workers import signals

    calls: list[str] = []
    monkeypatch.setattr(signals, "close_db", lambda: calls.append("closed"))
    signals.register_worker_signal_hooks()
    signals.register_worker_signal_hooks()

    with caplog.at_level(logging.INFO):
        worker_shutdown.send(sender=object())

    assert calls == ["closed"]
    shutdown_records = [
        record for record in caplog.records if record.getMessage() == "worker.shutdown"
    ]
    assert len(shutdown_records) == 1
    assert shutdown_records[0].__dict__["graceful"] is True
