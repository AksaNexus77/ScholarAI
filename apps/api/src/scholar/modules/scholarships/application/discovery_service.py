"""Use cases for scholarship discovery (Model 11).

Discovery produces *candidates* from registered official sources and never
claims a scholarship is verified. Candidates are deduplicated by content
fingerprint, filtered to Master's-only fully funded/unknown funding, validated
against the official-source registry, and bounded by the run budget. Unknown
information stays ``Needs Verification`` by default.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.scholarships.application.source_adapters import (
    CandidateDraft,
    SourceAdapter,
    SourceAdapterResult,
    SourceFailure,
    SourceQuery,
)
from scholar.modules.scholarships.infrastructure.discovery_models import (
    CANDIDATE_FUNDING_STATUSES,
    DISCOVERY_STATUSES,
    SOURCE_TYPES,
    DiscoveryRun,
    OfficialSource,
)
from scholar.modules.scholarships.infrastructure.discovery_repository import (
    DiscoveryRepository,
    fingerprint,
)

__all__ = ["CandidateDraft", "DiscoveryResult", "DiscoveryService"]

MASTER_DEGREE_LEVEL = "masters"
TERMINAL_RUN_STATUSES = frozenset({"completed", "failed", "budget_exceeded"})
_DOMAIN_PATTERN = re.compile(
    r"^(?=.{3,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$"
)
RunDispatcher = Callable[[uuid.UUID, uuid.UUID, int], None]
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DiscoveryResult:
    """Outcome of a discovery execution."""

    run_id: uuid.UUID
    status: str
    candidate_count: int
    skipped: int
    failure_count: int = 0


def _normalize_domain(raw: str) -> str:
    domain = raw.strip().lower().rstrip(".")
    if not _DOMAIN_PATTERN.fullmatch(domain):
        raise ProblemException(
            422, "invalid_source_domain", "The source domain is not a valid hostname."
        )
    return domain


def _parse_official_url(raw: str) -> tuple[str, str] | None:
    url = raw.strip()
    if not url or len(url) > 2000 or any(ch.isspace() for ch in url):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme.lower() != "https" or parts.hostname is None:
        return None
    if parts.username is not None or parts.password is not None:
        return None
    try:
        _ = parts.port
    except ValueError:
        return None
    host = parts.hostname.lower().rstrip(".")
    if not _DOMAIN_PATTERN.fullmatch(host):
        return None
    return url, host


class DiscoveryService:
    """Register sources, run discovery, filter, and deduplicate candidates."""

    def __init__(
        self,
        repository: DiscoveryRepository,
        *,
        adapter: SourceAdapter | None = None,
        dispatcher: RunDispatcher | None = None,
    ) -> None:
        self._repository = repository
        self._adapter = adapter
        self._dispatcher = dispatcher

    def register_source(
        self,
        session: Session,
        *,
        domain: str,
        source_type: str,
        country: str | None = None,
        is_official: bool = True,
        notes: str | None = None,
    ) -> dict[str, object]:
        """Register or reuse an official source domain after validation."""
        if source_type not in SOURCE_TYPES:
            raise ProblemException(422, "invalid_source_type", "The source type is not recognised.")
        normalized = _normalize_domain(domain)
        source = self._repository.register_source(
            session,
            domain=normalized,
            source_type=source_type,
            country=country,
            is_official=is_official,
            notes=notes,
        )
        session.commit()
        return {
            "id": str(source.id),
            "domain": source.domain,
            "source_type": source.source_type,
            "country": source.country,
            "is_official": source.is_official,
            "last_verified_at": source.last_verified_at.isoformat()
            if source.last_verified_at
            else None,
        }

    def list_sources(self, session: Session) -> list[dict[str, object]]:
        """List the official source registry."""
        sources = self._repository.list_sources(session)
        return [
            {
                "id": str(source.id),
                "domain": source.domain,
                "source_type": source.source_type,
                "country": source.country,
                "is_official": source.is_official,
                "notes": source.notes,
                "last_verified_at": source.last_verified_at.isoformat()
                if source.last_verified_at
                else None,
            }
            for source in sources
        ]

    def start_run(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        scope: object | None = None,
    ) -> dict[str, object]:
        """Create a discovery run queued for a worker and dispatch it."""
        field_ids = getattr(scope, "field_ids", []) or []
        countries = getattr(scope, "countries", []) or []
        query = getattr(scope, "query", None)
        budget = getattr(scope, "budget", 25)
        if not isinstance(budget, int) or budget < 1:
            raise ProblemException(422, "invalid_discovery_budget", "Budget must be positive.")
        run = self._repository.create_run(
            session,
            user_id=user_id,
            query=query,
            field_ids=[str(value) for value in field_ids],
            countries=[str(value).strip().lower() for value in countries if str(value).strip()],
            budget=budget,
        )
        run_id = run.id
        session.commit()
        if self._dispatcher is not None:
            try:
                self._dispatcher(run_id, user_id, budget)
            except Exception:  # keep run queued for the scheduled sweep
                logger.warning("discovery.dispatch_failed", extra={"run_id": str(run_id)})
        return {
            "id": str(run_id),
            "status": "queued",
            "budget": budget,
            "candidate_count": 0,
        }

    def _match_official_source(
        self, host: str, sources: Iterable[OfficialSource]
    ) -> OfficialSource | None:
        matches = [
            source
            for source in sources
            if host == source.domain or host.endswith(f".{source.domain}")
        ]
        if not matches:
            return None
        return max(matches, key=lambda source: len(source.domain))

    def execute(
        self,
        session: Session,
        *,
        run_id: uuid.UUID,
        user_id: uuid.UUID,
        candidates: list[CandidateDraft],
        known_scholarship_urls: set[str] | None = None,
        failures: list[SourceFailure] | None = None,
        adapter_name: str = "ingest",
        provenance_extra: dict[str, object] | None = None,
    ) -> DiscoveryResult:
        """Apply validation, scope, filtering, budget, and deduplication.

        Idempotent: a terminal run returns its stored outcome without mutating
        candidates. All validation/fetch failures are persisted per candidate.
        """
        run = self._repository.get_run(session, run_id)
        if run is None or run.user_id != user_id:
            raise ProblemException(404, "discovery_run_not_found", "Discovery run not found.")
        if run.status in TERMINAL_RUN_STATUSES:
            return DiscoveryResult(
                run_id=run.id,
                status=run.status,
                candidate_count=run.candidate_count,
                skipped=run.skipped_count,
                failure_count=run.failure_count,
            )

        now = datetime.now(UTC)
        known = {value.strip().lower() for value in (known_scholarship_urls or set())}
        seen = self._repository.existing_fingerprints(session)
        sources = self._repository.list_sources(session)
        countries = {str(value).strip().lower() for value in (run.countries or []) if value}
        accepted = 0
        skipped = 0
        failure_count = 0
        budget_reached = False

        run.status = "running"
        if run.started_at is None:
            run.started_at = now

        def record_failure(
            reason_code: str,
            message: str,
            title: str | None = None,
            url: str | None = None,
        ) -> None:
            nonlocal failure_count
            self._repository.add_failure(
                session,
                run=run,
                reason_code=reason_code,
                message=message,
                title=title,
                url=url,
            )
            failure_count += 1

        for failure in failures or []:
            record_failure(failure.reason_code, failure.message, failure.title, failure.url)

        for draft in candidates:
            title = (draft.title or "").strip()
            if not title or len(title) > 300:
                record_failure(
                    "invalid_title",
                    "Candidate title must be between 1 and 300 characters.",
                    title=draft.title,
                    url=draft.url,
                )
                continue
            parsed = _parse_official_url(draft.url)
            if parsed is None:
                record_failure(
                    "invalid_url",
                    "Candidate URL must be an HTTPS URL without embedded credentials.",
                    title=title,
                    url=draft.url,
                )
                continue
            url, host = parsed
            source = self._match_official_source(host, sources)
            if source is None or not source.is_official:
                record_failure(
                    "source_not_official",
                    "Candidate domain is not a registered official source.",
                    title=title,
                    url=url,
                )
                continue
            if draft.source_type not in SOURCE_TYPES:
                record_failure(
                    "invalid_source_type",
                    "Candidate source type is not recognised.",
                    title=title,
                    url=url,
                )
                continue
            if draft.source_type != source.source_type:
                record_failure(
                    "source_type_mismatch",
                    "Candidate source type does not match the official source registry.",
                    title=title,
                    url=url,
                )
                continue
            if draft.degree_level != MASTER_DEGREE_LEVEL:
                skipped += 1
                continue
            if draft.funding_status not in CANDIDATE_FUNDING_STATUSES:
                record_failure(
                    "invalid_funding_status",
                    "Candidate funding status is not recognised.",
                    title=title,
                    url=url,
                )
                continue
            if draft.funding_status == "not_fully_funded":
                skipped += 1
                continue
            country = (draft.country or "").strip()
            if countries and country.lower() not in countries:
                skipped += 1
                continue
            if url.strip().lower() in known:
                skipped += 1
                continue
            value = fingerprint(title, url)
            if value in seen:
                skipped += 1
                continue
            if accepted >= run.budget:
                budget_reached = True
                break
            provenance: dict[str, object] = {
                "adapter": adapter_name,
                "source_id": str(source.id),
                "source_domain": source.domain,
                "source_last_verified_at": source.last_verified_at.isoformat()
                if source.last_verified_at
                else None,
                "retrieved_at": now.isoformat(),
            }
            if provenance_extra:
                provenance.update(provenance_extra)
            self._repository.add_candidate(
                session,
                run=run,
                title=title,
                url=url,
                domain=host,
                source_type=source.source_type,
                country=country or None,
                degree_level=draft.degree_level,
                funding_status=draft.funding_status,
                fingerprint_value=value,
                dedup_key=value,
                provenance=provenance,
                last_verified_at=None,
            )
            seen.add(value)
            accepted += 1

        run.candidate_count = accepted
        run.skipped_count = skipped
        run.failure_count = failure_count
        self._repository.finalize_run(
            session,
            run,
            status="budget_exceeded" if budget_reached else "completed",
            error="run_budget_exceeded" if budget_reached else None,
        )
        session.commit()
        return DiscoveryResult(
            run_id=run.id,
            status=run.status,
            candidate_count=accepted,
            skipped=skipped,
            failure_count=failure_count,
        )

    def run_adapter(
        self,
        session: Session,
        *,
        run_id: uuid.UUID,
        adapter: SourceAdapter | None = None,
    ) -> DiscoveryResult:
        """Fetch from the configured adapter and ingest the result for a run."""
        run = self._repository.get_run(session, run_id)
        if run is None:
            raise ProblemException(404, "discovery_run_not_found", "Discovery run not found.")
        if run.status in TERMINAL_RUN_STATUSES:
            return DiscoveryResult(
                run_id=run.id,
                status=run.status,
                candidate_count=run.candidate_count,
                skipped=run.skipped_count,
                failure_count=run.failure_count,
            )
        selected = adapter or self._adapter
        if selected is None:
            raise ProblemException(422, "no_source_adapter", "No source adapter is configured.")
        query = SourceQuery(
            run_id=run.id,
            query=run.query,
            field_ids=tuple(str(value) for value in (run.field_ids or [])),
            countries=tuple(str(value) for value in (run.countries or [])),
            budget=run.budget,
        )
        try:
            fetched: SourceAdapterResult = selected.fetch(query)
        except Exception as exc:
            if run.status not in TERMINAL_RUN_STATUSES:
                run.status = "running"
                if run.started_at is None:
                    run.started_at = datetime.now(UTC)
                self._repository.add_failure(
                    session,
                    run=run,
                    reason_code="adapter_error",
                    message=f"Source adapter failed: {type(exc).__name__}",
                )
                run.failure_count = (run.failure_count or 0) + 1
                self._repository.finalize_run(session, run, status="failed", error="adapter_error")
                session.commit()
            return DiscoveryResult(
                run_id=run.id,
                status=run.status,
                candidate_count=run.candidate_count,
                skipped=run.skipped_count,
                failure_count=run.failure_count,
            )
        return self.execute(
            session,
            run_id=run.id,
            user_id=run.user_id,
            candidates=fetched.candidates,
            failures=fetched.failures,
            adapter_name=selected.name,
        )

    def _run_dict(
        self,
        session: Session,
        run: DiscoveryRun,
        *,
        include_candidates: bool,
        limit: int = 100,
    ) -> dict[str, object]:
        candidates = (
            self._repository.list_candidates(session, run_id=run.id, limit=limit)
            if include_candidates
            else []
        )
        failures = (
            self._repository.list_failures(session, run_id=run.id, limit=limit)
            if include_candidates
            else []
        )
        return {
            "id": str(run.id),
            "status": run.status,
            "query": run.query,
            "budget": run.budget,
            "candidate_count": run.candidate_count,
            "skipped_count": run.skipped_count or 0,
            "failure_count": run.failure_count or 0,
            "error": run.error,
            "created_at": run.created_at.isoformat(),
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "candidates": [
                {
                    "id": str(candidate.id),
                    "title": candidate.title,
                    "url": candidate.url,
                    "domain": candidate.domain,
                    "source_type": candidate.source_type,
                    "country": candidate.country,
                    "degree_level": candidate.degree_level,
                    "funding_status": candidate.funding_status,
                    "scholarship_id": str(candidate.scholarship_id)
                    if candidate.scholarship_id
                    else None,
                    "is_duplicate": candidate.is_duplicate,
                    "provenance": candidate.provenance or {},
                    "last_verified_at": candidate.last_verified_at.isoformat()
                    if candidate.last_verified_at
                    else None,
                }
                for candidate in candidates
            ],
            "failures": [
                {
                    "id": str(failure.id),
                    "title": failure.title,
                    "url": failure.url,
                    "reason_code": failure.reason_code,
                    "message": failure.message,
                    "created_at": failure.created_at.isoformat(),
                }
                for failure in failures
            ],
        }

    def list_run(
        self, session: Session, *, run_id: uuid.UUID, user_id: uuid.UUID, limit: int = 100
    ) -> dict[str, object] | None:
        """Return one run with its candidates, enforcing ownership."""
        run = self._repository.get_run(session, run_id)
        if run is None or run.user_id != user_id:
            return None
        return self._run_dict(session, run, include_candidates=True, limit=limit)

    def list_runs(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        offset: int,
        limit: int,
    ) -> tuple[list[dict[str, object]], int]:
        """List a student's discovery runs with a total count."""
        runs, total = self._repository.user_runs(
            session, user_id=user_id, offset=offset, limit=limit
        )
        items = [self._run_dict(session, run, include_candidates=False) for run in runs]
        return items, total

    def validate_status(self, status: str) -> None:
        """Reject unknown run statuses used by query parameters."""
        if status not in DISCOVERY_STATUSES:
            raise ProblemException(
                422, "invalid_discovery_status", "The discovery status is not recognised."
            )
