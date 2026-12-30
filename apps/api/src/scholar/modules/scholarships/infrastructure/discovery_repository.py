"""Persistence for official sources, discovery runs, and candidates."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from scholar.modules.scholarships.infrastructure.discovery_models import (
    DiscoveryCandidate,
    DiscoveryIngestionFailure,
    DiscoveryRun,
    OfficialSource,
)


def fingerprint(title: str, url: str) -> str:
    """Return a stable content fingerprint for deduplication."""
    normalized = f"{title.strip().lower()}|{url.strip().lower()}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class DiscoveryRepository:
    """Persist discovery runs, candidates, and the official source registry."""

    def register_source(
        self,
        session: Session,
        *,
        domain: str,
        source_type: str,
        country: str | None = None,
        is_official: bool = True,
        notes: str | None = None,
    ) -> OfficialSource:
        """Insert an official source if its domain is not already registered."""
        existing = session.scalar(select(OfficialSource).where(OfficialSource.domain == domain))
        if existing is not None:
            return existing
        source = OfficialSource(
            domain=domain,
            source_type=source_type,
            country=country,
            is_official=is_official,
            notes=notes,
            last_verified_at=utcnow() if is_official else None,
        )
        session.add(source)
        session.flush()
        return source

    def list_sources(self, session: Session) -> list[OfficialSource]:
        """List all registered official sources ordered by domain."""
        return list(session.scalars(select(OfficialSource).order_by(OfficialSource.domain)))

    def create_run(
        self,
        session: Session,
        *,
        user_id: uuid.UUID,
        query: str | None,
        field_ids: list[str],
        countries: list[str],
        budget: int,
    ) -> DiscoveryRun:
        """Create a queued discovery run."""
        run = DiscoveryRun(
            user_id=user_id,
            status="queued",
            query=query,
            field_ids=field_ids,
            countries=countries,
            budget=budget,
        )
        session.add(run)
        session.flush()
        return run

    def get_run(self, session: Session, run_id: uuid.UUID) -> DiscoveryRun | None:
        """Return one run regardless of owner (ownership is enforced by the caller)."""
        return session.get(DiscoveryRun, run_id)

    def queued_runs(self, session: Session, *, limit: int = 25) -> list[DiscoveryRun]:
        """Return queued runs in creation order for scheduled processing."""
        return list(
            session.scalars(
                select(DiscoveryRun)
                .where(DiscoveryRun.status == "queued")
                .order_by(DiscoveryRun.created_at.asc())
                .limit(limit)
            )
        )

    def user_runs(
        self, session: Session, *, user_id: uuid.UUID, offset: int, limit: int
    ) -> tuple[list[DiscoveryRun], int]:
        """List a student's runs with offset pagination and a total count."""
        base = select(DiscoveryRun).where(DiscoveryRun.user_id == user_id)
        total = (
            session.scalar(
                select(func.count())
                .select_from(DiscoveryRun)
                .where(DiscoveryRun.user_id == user_id)
            )
            or 0
        )
        rows = session.scalars(
            base.order_by(DiscoveryRun.created_at.desc()).offset(offset).limit(limit)
        )
        return list(rows), int(total)

    def list_candidates(
        self, session: Session, *, run_id: uuid.UUID, limit: int = 100
    ) -> list[DiscoveryCandidate]:
        """List candidates for a run, official sources first and then by title."""
        return list(
            session.scalars(
                select(DiscoveryCandidate)
                .where(DiscoveryCandidate.run_id == run_id)
                .order_by(
                    DiscoveryCandidate.is_duplicate.asc(),
                    DiscoveryCandidate.created_at.asc(),
                    DiscoveryCandidate.title.asc(),
                )
                .limit(limit)
            )
        )

    def existing_fingerprints(self, session: Session) -> set[str]:
        """Return fingerprints already persisted across all runs."""
        return set(session.scalars(select(DiscoveryCandidate.fingerprint).distinct()))

    def add_candidate(
        self,
        session: Session,
        *,
        run: DiscoveryRun,
        title: str,
        url: str,
        domain: str,
        source_type: str,
        country: str | None,
        degree_level: str,
        funding_status: str,
        fingerprint_value: str,
        dedup_key: str,
        scholarship_id: uuid.UUID | None = None,
        is_duplicate: bool = False,
        provenance: dict[str, object] | None = None,
        last_verified_at: datetime | None = None,
    ) -> DiscoveryCandidate:
        """Insert a candidate, enforcing the per-run uniqueness constraint."""
        candidate = DiscoveryCandidate(
            run_id=run.id,
            scholarship_id=scholarship_id,
            title=title,
            url=url,
            domain=domain,
            source_type=source_type,
            country=country,
            degree_level=degree_level,
            funding_status=funding_status,
            fingerprint=fingerprint_value,
            dedup_key=dedup_key,
            is_duplicate=is_duplicate,
            provenance=provenance or {},
            last_verified_at=last_verified_at,
        )
        session.add(candidate)
        session.flush()
        return candidate

    def add_failure(
        self,
        session: Session,
        *,
        run: DiscoveryRun,
        reason_code: str,
        message: str,
        title: str | None = None,
        url: str | None = None,
    ) -> DiscoveryIngestionFailure:
        """Persist one rejected or failed candidate ingestion attempt."""
        failure = DiscoveryIngestionFailure(
            run_id=run.id,
            title=title,
            url=url,
            reason_code=reason_code,
            message=message,
        )
        session.add(failure)
        session.flush()
        return failure

    def list_failures(
        self, session: Session, *, run_id: uuid.UUID, limit: int = 100
    ) -> list[DiscoveryIngestionFailure]:
        """List recorded ingestion failures for a run."""
        return list(
            session.scalars(
                select(DiscoveryIngestionFailure)
                .where(DiscoveryIngestionFailure.run_id == run_id)
                .order_by(DiscoveryIngestionFailure.created_at.asc())
                .limit(limit)
            )
        )

    def finalize_run(
        self,
        session: Session,
        run: DiscoveryRun,
        *,
        status: str,
        error: str | None = None,
    ) -> None:
        """Set the terminal run status and completion timestamp."""
        run.status = status
        run.error = error
        run.completed_at = datetime.now(UTC)
        session.flush()

    def count_candidates(self, session: Session, run_id: uuid.UUID) -> int:
        """Return the number of candidates recorded for a run."""
        return int(
            session.scalar(
                select(func.count())
                .select_from(DiscoveryCandidate)
                .where(DiscoveryCandidate.run_id == run_id)
            )
            or 0
        )


def utcnow() -> datetime:
    """Return the current UTC time."""
    return datetime.now(UTC)
