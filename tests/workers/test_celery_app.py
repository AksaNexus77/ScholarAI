"""Tests for Celery application configuration, routing, and discovery."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from celery.app.routes import MapRoute

from scholar.core.config import ConfigurationError, Settings
from workers.envelope import JobEnvelope

REPO_ROOT = Path(__file__).resolve().parents[2]

EXPECTED_QUEUES = {
    "research",
    "verification",
    "documents",
    "assessment",
    "ai",
    "notifications",
    "maintenance",
}

QUEUE_TASK_PREFIXES = [
    ("research", "workers.tasks.research.verify_source"),
    ("verification", "workers.tasks.verification.check_claims"),
    ("documents", "workers.tasks.documents.extract_text"),
    ("assessment", "workers.tasks.assessment.run_rules"),
    ("ai", "workers.tasks.ai.run_agent_step"),
    ("notifications", "workers.tasks.notifications.dispatch"),
    ("maintenance", "workers.tasks.maintenance.cleanup"),
]


def _subprocess_env(base_env: dict[str, str]) -> dict[str, str]:
    env = os.environ.copy()
    env.update(base_env)
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{REPO_ROOT}{os.pathsep}{existing_pythonpath}" if existing_pythonpath else str(REPO_ROOT)
    )
    return env


def test_celery_app_loads_settings_and_safety_defaults(settings: Settings) -> None:
    from workers.celery_app import (
        CELERY_APP_NAME,
        DEFAULT_QUEUE,
        QUEUE_NAMES,
        TASK_ROUTES,
        create_celery_app,
    )

    app = create_celery_app(settings, configure_logs=False)
    assert app.main == CELERY_APP_NAME
    assert [queue.name for queue in app.conf.task_queues] == list(QUEUE_NAMES)
    assert set(QUEUE_NAMES) == EXPECTED_QUEUES
    assert len(QUEUE_NAMES) == 7
    assert app.conf.task_default_queue == DEFAULT_QUEUE == "maintenance"
    assert app.conf.task_routes == TASK_ROUTES
    assert app.conf.broker_url == settings.redis_url.get_secret_value()
    assert app.conf.result_backend == settings.redis_url.get_secret_value()
    assert app.conf.task_acks_late is True
    assert app.conf.task_reject_on_worker_lost is True
    assert app.conf.worker_prefetch_multiplier == 1
    assert app.conf.task_time_limit == 600
    assert app.conf.task_soft_time_limit == 540
    assert app.conf.task_serializer == "json"
    assert app.conf.result_serializer == "json"
    assert app.conf.accept_content == ["json"]
    assert app.conf.enable_utc is True
    assert str(app.conf.timezone) == "UTC"
    from workers.schedules import BEAT_SCHEDULE

    assert app.conf.beat_schedule == BEAT_SCHEDULE
    assert "deadline-reminders" in BEAT_SCHEDULE


@pytest.mark.parametrize(("queue", "task_name"), QUEUE_TASK_PREFIXES)
def test_queue_routes_map_each_queue_prefix(queue: str, task_name: str) -> None:
    from workers.celery_app import TASK_ROUTES

    assert MapRoute(TASK_ROUTES)(task_name) == {"queue": queue}


def test_system_ping_route_uses_maintenance_queue() -> None:
    from workers.celery_app import TASK_ROUTES
    from workers.tasks.system import PING_TASK_NAME

    assert MapRoute(TASK_ROUTES)(PING_TASK_NAME) == {"queue": "maintenance"}


def test_notifications_task_is_registered_and_queued(settings: Settings) -> None:
    from workers.celery_app import TASK_MODULES, TASK_ROUTES, create_celery_app
    from workers.tasks.notifications import REMIND_TASK_NAME

    assert "workers.tasks.notifications" in TASK_MODULES
    assert MapRoute(TASK_ROUTES)(REMIND_TASK_NAME) == {"queue": "notifications"}
    app = create_celery_app(settings, configure_logs=False)
    assert REMIND_TASK_NAME in app.tasks


def test_process_role_detection() -> None:
    from workers.celery_app import resolve_process_role

    assert resolve_process_role(["celery", "-A", "workers.celery_app", "worker"]) == "worker"
    assert resolve_process_role(["celery", "-A", "workers.celery_app", "beat"]) == "scheduler"


def test_invalid_config_fails_fast_without_leaking_secrets(
    base_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from workers.celery_app import create_celery_app

    monkeypatch.delenv("REDIS_URL")
    with pytest.raises(ConfigurationError) as exc_info:
        create_celery_app(env_file=None, configure_logs=False)
    message = str(exc_info.value)
    assert "REDIS_URL" in message
    assert base_env["SESSION_PEPPER"] not in message


def test_system_ping_task_is_discovered_and_idempotent(settings: Settings) -> None:
    from workers.celery_app import create_celery_app
    from workers.tasks.system import PING_TASK_NAME

    app = create_celery_app(settings, configure_logs=False)
    app.loader.import_default_modules()
    app.finalize()

    assert PING_TASK_NAME in app.tasks
    task = app.tasks[PING_TASK_NAME]
    first = task.run()
    second = task.run(
        JobEnvelope(
            workflow_id="workflow-1",
            task_id="task-1",
            idempotency_key="idem-1",
            input={"revision": 2},
        ).model_dump()
    )
    repeat = task.run(
        JobEnvelope(
            workflow_id="workflow-1",
            task_id="task-1",
            idempotency_key="idem-1",
            input={"revision": 2},
        ).model_dump()
    )
    assert first == {
        "status": "succeeded",
        "task_id": "system-ping",
        "idempotency_key": "system-ping",
        "ok": True,
    }
    assert (
        second
        == repeat
        == {
            "status": "succeeded",
            "task_id": "task-1",
            "idempotency_key": "idem-1",
            "ok": True,
        }
    )
    assert (
        JobEnvelope.model_validate(
            {
                "workflow_id": "workflow-1",
                "task_id": "task-1",
                "idempotency_key": "idem-1",
                "input": {"revision": 2},
            }
        ).schema_version
        == 1
    )


def test_ping_rejects_invalid_envelope(settings: Settings) -> None:
    from workers.base import PermanentTaskError
    from workers.celery_app import create_celery_app
    from workers.tasks.system import PING_TASK_NAME

    app = create_celery_app(settings, configure_logs=False)
    app.loader.import_default_modules()
    app.finalize()
    task = app.tasks[PING_TASK_NAME]
    with pytest.raises(PermanentTaskError):
        task.run({"workflow_id": "missing-idempotency-key"})


def test_celery_cli_resolves_workers_celery_app(base_env: dict[str, str], tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "celery", "-A", "workers.celery_app", "report"],
        cwd=tmp_path,
        env=_subprocess_env(base_env),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "workers.tasks.system" in result.stdout
    assert "celery:" in result.stdout


def test_importing_worker_app_with_missing_config_fails_fast(
    base_env: dict[str, str], tmp_path: Path
) -> None:
    env = _subprocess_env(base_env)
    env.pop("REDIS_URL", None)
    result = subprocess.run(
        [sys.executable, "-c", "import workers.celery_app"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode != 0
    assert "REDIS_URL" in result.stderr
    assert base_env["SESSION_PEPPER"] not in result.stderr
