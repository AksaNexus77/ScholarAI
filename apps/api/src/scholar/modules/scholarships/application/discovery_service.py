"""Use cases for scholarship discovery (Model 11).

Discovery produces *candidates* from an official-source registry and never
claims a scholarship is verified. Candidates are deduplicated by content
fingerprint and filtered to the discovery scope (Master's and, when requested,
fully funded). Unknown information stays ``Needs Verification`` by default.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.scholarships.infrastructure.discovery_models import (
    DISCOVERY_STATUSES,
    SOURCE_TYPES,
)
from scholar.modules.scholarships.infrastructure.discovery_repository import (
    DiscoveryRepository,
    fingerprint,
)

MASTER_DEGREE_LEVEL = "masters"


@dataclass(frozen=True)
class CandidateDraft:
    """A candidate extracted (by a worker/adapter) from an official source."""

    title: str
    url: str
    source_type: str
    country: str | None
    degree_level: str
    funding_status: str

    @property
    def domain(self) -> str:
        """Extract the hostname from the candidate URL."""
        from urllib.parse import urlparse

        return urlparse(self.url).netloc.lower()


@dataclass(frozen=True)
class DiscoveryResult:
    """Outcome of a discovery execution."""

    run_id: uuid.UUID
    status: str
    candidate_count: int
    skipped: int


class DiscoveryService:
    """Register sources, run discovery, filter, and deduplicate candidates."""

    def __init__(self, repository: DiscoveryRepository) -> None:
        self._repository = repository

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
        """Register or reuse an official source domain."""
        if source_type not in SOURCE_TYPES:
            raise ProblemException(
                422, "invalid_source_type", "The source type is not recognised."
            )
        source = self._repository.register_source(
            session,
            domain=domain,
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
        """Create a discovery run queued for a worker."""
        field_ids = getattr(scope, "field_ids", []) or []
        countries = getattr(scope, "countries", []) or []
        query = getattr(scope, "query", None)
        budget = getattr(scope, "budget", 25)
        run = self._repository.create_run(
            session,
            user_id=user_id,
            query=query,
            field_ids=[str(value) for value in field_ids],
            countries=[value.lower() for value in countries],
            budget=budget,
        )
        session.commit()
        return {
            "id": str(run.id),
            "status": run.status,
            "budget": run.budget,
            "candidate_count": 0,
        }

    def execute(
        self,
        session: Session,
        *,
        run_id: uuid.UUID,
        user_id: uuid.UUID,
        candidates: list[CandidateDraft],
        known_scholarship_urls: set[str] | None = None,
    ) -> DiscoveryResult:
        """Apply scope, filtering, and deduplication to a batch of drafts.

        This is deterministic and is the single place where discovery rules are
        enforced. Non-Master's drafts are skipped; a partially funded mark is
        retained only when the source explicitly says so, otherwise funding stays
        ``unverified`` (Needs Verification).
        """
        run = self._repository.get_run(session, run_id)
        if run is None or run.user_id != user_id:
            raise ProblemException(404, "discovery_run_not_found", "Discovery run not found.")

        known = known_scholarship_urls or set()
        seen = self._repository.existing_fingerprints(session)
        accepted = 0
        skipped = 0

        run.status = "running"
        run.started_at = datetime.now(UTC)
        for draft in candidates:
            if draft.degree_level not in (MASTER_DEGREE_LEVEL, "unknown"):
                skipped += 1
                continue
            if draft.degree_level == "other":
                skipped += 1
                continue
            if draft.funding_status == "not_fully_funded":
                skipped += 1
                continue
            url_key = draft.url.strip().lower()
            if url_key in known:
                skipped += 1
                continue
            value = fingerprint(draft.title, draft.url)
            if value in seen:
                skipped += 1
                continue
            dedup_key = hashlib.sha256(
                f"{draft.title.strip().lower()}|{draft.domain.strip().lower()}".encode()
            ).hexdigest()
            funding = (
                draft.funding_status
                if draft.funding_status in ("fully_funded", "unverified", "unknown")
                else "unknown"
            )
            self._repository.add_candidate(
                session,
                run=run,
                title=draft.title,
                url=draft.url,
                domain=draft.domain,
                source_type=draft.source_type,
                country=draft.country,
                degree_level=draft.degree_level,
                funding_status=funding,
                fingerprint_value=value,
                dedup_key=dedup_key,
            )
            seen.add(value)
            accepted += 1

        run.candidate_count = accepted
        self._repository.finalize_run(session, run, status="completed")
        session.commit()
        return DiscoveryResult(
            run_id=run.id, status=run.status, candidate_count=accepted, skipped=skipped
        )

    def list_run(
        self, session: Session, *, run_id: uuid.UUID, user_id: uuid.UUID, limit: int = 100
    ) -> dict[str, object] | None:
        """Return one run with its candidates, enforcing ownership."""
        run = self._repository.get_run(session, run_id)
        if run is None or run.user_id != user_id:
            return None
        candidates = self._repository.list_candidates(session, run_id=run_id, limit=limit)
        return {
            "id": str(run.id),
            "status": run.status,
            "query": run.query,
            "budget": run.budget,
            "candidate_count": run.candidate_count,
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
                }
                for candidate in candidates
            ],
        }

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
        items: list[dict[str, object]] = [
            {
                "id": str(run.id),
                "status": run.status,
                "query": run.query,
                "budget": run.budget,
                "candidate_count": run.candidate_count,
                "created_at": run.created_at.isoformat(),
                "completed_at": run.completed_at.isoformat() if run.completed_at else None,
                "candidates": [],
            }
            for run in runs
        ]
        return items, total

    def validate_status(self, status: str) -> None:
        """Reject unknown run statuses used by query parameters."""
        if status not in DISCOVERY_STATUSES:
            raise ProblemException(
                422, "invalid_discovery_status", "The discovery status is not recognised."
            )