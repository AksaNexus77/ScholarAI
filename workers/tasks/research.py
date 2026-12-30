"""Research queue tasks for controlled scholarship discovery (Model 11).

Tasks accept only strict job envelopes and use deterministic fixture/mock
adapters; they never scrape external sites directly.
"""

from __future__ import annotations

import uuid
from typing import Any

from celery import shared_task

from scholar.core.db import get_session_factory
from scholar.modules.scholarships.application.discovery_service import DiscoveryService
from scholar.modules.scholarships.application.source_adapters import (
    CandidateDraft,
    FixtureSourceAdapter,
    SourceFailure,
)
from scholar.modules.scholarships.infrastructure.discovery_repository import (
    DiscoveryRepository,
)
from workers.base import PermanentTaskError, ScholarTask
from workers.envelope import JobEnvelope, JobStatus

DISCOVERY_TASK_NAME = "workers.tasks.research.run_discovery"


def scheduled_discovery_envelope() -> dict[str, object]:
    """Return a valid default envelope for scheduled queued-run sweeps."""
    return JobEnvelope(
        workflow_id="scheduled-discovery",
        task_id="scheduled-discovery-refresh",
        idempotency_key="scheduled-discovery-refresh",
        input={},
    ).model_dump()


def _fixture_candidates(raw: object) -> list[CandidateDraft]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise PermanentTaskError("fixture_candidates must be a list")
    drafts: list[CandidateDraft] = []
    for item in raw:
        if not isinstance(item, dict):
            raise PermanentTaskError("fixture candidate must be an object")
        drafts.append(
            CandidateDraft(
                title=str(item.get("title", "")),
                url=str(item.get("url", "")),
                source_type=str(item.get("source_type", "other")),
                country=str(item["country"]) if item.get("country") is not None else None,
                degree_level=str(item.get("degree_level", "unknown")),
                funding_status=str(item.get("funding_status", "unverified")),
            )
        )
    return drafts


def _fixture_failures(raw: object) -> list[SourceFailure]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise PermanentTaskError("fixture_failures must be a list")
    failures: list[SourceFailure] = []
    for item in raw:
        if not isinstance(item, dict):
            raise PermanentTaskError("fixture failure must be an object")
        failures.append(
            SourceFailure(
                reason_code=str(item.get("reason_code", "adapter_error")),
                message=str(item.get("message", "Fixture adapter failure.")),
                title=str(item["title"]) if item.get("title") is not None else None,
                url=str(item["url"]) if item.get("url") is not None else None,
            )
        )
    return failures


def _handle_run_discovery(envelope: JobEnvelope) -> dict[str, Any]:
    raw_run_id = envelope.input.get("run_id")
    adapter = FixtureSourceAdapter(
        _fixture_candidates(envelope.input.get("fixture_candidates")),
        _fixture_failures(envelope.input.get("fixture_failures")),
        name=str(envelope.input.get("adapter_name", "fixture")),
    )
    with get_session_factory()() as session:
        repository = DiscoveryRepository()
        service = DiscoveryService(repository)
        if raw_run_id is not None:
            try:
                run_id = uuid.UUID(str(raw_run_id))
            except ValueError as exc:
                raise PermanentTaskError("invalid discovery run id") from exc
            run = repository.get_run(session, run_id)
            if run is None:
                raise PermanentTaskError("discovery run not found")
            result = service.run_adapter(session, run_id=run.id, adapter=adapter)
            return {
                "status": JobStatus.SUCCEEDED.value,
                "task_id": envelope.task_id,
                "run_id": str(run.id),
                "run_status": result.status,
                "candidate_count": result.candidate_count,
                "skipped": result.skipped,
                "failure_count": result.failure_count,
            }

        processed: list[dict[str, object]] = []
        for run in repository.queued_runs(session, limit=25):
            result = service.run_adapter(session, run_id=run.id, adapter=adapter)
            processed.append(
                {
                    "run_id": str(run.id),
                    "status": result.status,
                    "candidate_count": result.candidate_count,
                    "failure_count": result.failure_count,
                }
            )
        return {
            "status": JobStatus.SUCCEEDED.value,
            "task_id": envelope.task_id,
            "processed": processed,
        }


@shared_task(bind=True, base=ScholarTask, name=DISCOVERY_TASK_NAME)
def run_discovery(self: ScholarTask, payload: dict[str, object] | None = None) -> dict[str, Any]:
    """Execute one queued discovery run or sweep queued runs idempotently."""
    envelope_payload = payload if payload is not None else scheduled_discovery_envelope()
    return self.run_envelope(envelope_payload, _handle_run_discovery)
