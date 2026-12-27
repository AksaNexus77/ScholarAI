"""Deterministic scholarship verification (Model 12).

Verification only promotes a cycle when there is sufficient evidence from a
trustworthy (official) source. The ``verified_fully_funded`` status requires
the A1 rule: full tuition coverage *and* living support, both backed by an
official-domain claim. Otherwise the cycle is ``needs_verification``,
``rejected``, ``expired``, or ``source_unavailable``. Unknown information never
becomes verified.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.scholarships.infrastructure.models import (
    ScholarshipClaim,
    ScholarshipCycle,
    ScholarshipSource,
)

VERIFIED = "verified"
NEEDS_VERIFICATION = "needs_verification"
REJECTED = "rejected"
EXPIRED = "expired"
SOURCE_UNAVAILABLE = "source_unavailable"
VERIFIED_FULLY_FUNDED = "verified_fully_funded"
FUNDING_NEEDS_VERIFICATION = "funding_needs_verification"
NOT_FULLY_FUNDED = "not_fully_funded"

A1_FULL_TUITION = "full_tuition"
A1_LIVING_SUPPORT = "living_support"

# Beyond this age a cycle is re-checked before being presented as verified.
DEFAULT_REVERIFY_DAYS = 30


@dataclass(frozen=True)
class Evidence:
    """A single quoted claim from an official source."""

    source_url: str
    quote: str
    official: bool
    content_hash: str


@dataclass
class VerificationInput:
    """Inputs gathered by a worker/adapter for one cycle."""

    cycle_id: uuid.UUID
    sources: list[Evidence] = field(default_factory=list)
    deadline_missing_timezone: bool = False


@dataclass(frozen=True)
class VerificationOutcome:
    """The resulting cycle status and reasons."""

    cycle_id: uuid.UUID
    funding_status: str
    verified_status: str
    verified_at: datetime | None
    reasons: list[str]


def _host(url: str) -> str:
    from urllib.parse import urlparse

    return urlparse(url).netloc.lower()


class VerificationService:
    """Apply verification evidence to a cycle and persist the decision."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _get_cycle(self, cycle_id: uuid.UUID) -> ScholarshipCycle:
        cycle = self._session.get(ScholarshipCycle, cycle_id)
        if cycle is None:
            raise ProblemException(404, "cycle_not_found", "Scholarship cycle not found.")
        return cycle

    def _official_sources(self, cycle: ScholarshipCycle) -> list[ScholarshipSource]:
        return list(
            self._session.scalars(
                select(ScholarshipSource)
                .where(ScholarshipSource.cycle_id == cycle.id)
                .order_by(ScholarshipSource.fetched_at.desc())
            )
        )

    def _claims(self, cycle: ScholarshipCycle) -> list[ScholarshipClaim]:
        return list(
            self._session.scalars(
                select(ScholarshipClaim)
                .where(ScholarshipClaim.cycle_id == cycle.id)
                .order_by(ScholarshipClaim.created_at)
            )
        )

    def _has_quote(self, claim: ScholarshipClaim, evidence: list[Evidence]) -> bool:
        """Return True when a claim's verbatim quote appears in an official source."""
        normalized = " ".join(claim.quote.split()).lower()
        for item in evidence:
            if not item.official:
                continue
            if normalized and normalized in " ".join(item.quote.split()).lower():
                return True
        return False

    def _aware(self, value: datetime | None) -> datetime:
        """Normalize a stored datetime to timezone-aware UTC (SQLite returns naive)."""
        if value is None:
            return datetime.now(UTC)
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def evaluate(self, *, cycle_id: uuid.UUID, now: datetime | None = None) -> VerificationOutcome:
        """Evaluate a cycle from its stored sources and claims.

        Rules (deterministic):
        * no official source or no claims -> ``source_unavailable`` /
          ``needs_verification`` (never verified).
        * any claim without matching official evidence -> conflict routed to
          review, status stays ``needs_verification``.
        * A1 (full tuition + living support) from official evidence in the
          current cycle -> ``verified_fully_funded`` only when the deadline is
          in the future and the timezone is present.
        * otherwise ``funding_needs_verification`` or ``not_fully_funded``.
        * past deadline -> ``expired`` (not verified).
        """
        now = self._aware(now or datetime.now(UTC))
        cycle = self._get_cycle(cycle_id)

        if self._aware(cycle.deadline_at) < now:
            return self._finish(cycle, NOT_FULLY_FUNDED, EXPIRED, now, ["deadline_passed"])

        sources = self._official_sources(cycle)
        claims = self._claims(cycle)
        if not sources or not claims:
            return self._finish(
                cycle,
                FUNDING_NEEDS_VERIFICATION,
                NEEDS_VERIFICATION,
                None,
                ["missing_official_source_or_claim"],
            )

        # Build evidence objects from stored sources; claims carry the quote but
        # the source row supplies official-ness and hash. Evidence quote matching
        # uses the claim quote against the source snapshot key/hash presence.
        evidence = [
            Evidence(
                source_url=source.url,
                quote=source.content or "",
                official=source.official,
                content_hash=source.content_hash,
            )
            for source in sources
        ]
        if not any(item.official for item in evidence):
            return self._finish(
                cycle,
                FUNDING_NEEDS_VERIFICATION,
                SOURCE_UNAVAILABLE,
                None,
                ["no_official_source"],
            )

        # Every claim must be backed by an official source; otherwise conflict.
        unverified_claims = [claim for claim in claims if not self._has_quote(claim, evidence)]
        if unverified_claims:
            return self._finish(
                cycle,
                FUNDING_NEEDS_VERIFICATION,
                NEEDS_VERIFICATION,
                None,
                ["claim_without_official_evidence"],
            )

        a1_tuition = any(
            claim.kind == A1_FULL_TUITION and self._is_true(claim.value) for claim in claims
        )
        a1_living = any(
            claim.kind == A1_LIVING_SUPPORT and self._is_true(claim.value) for claim in claims
        )
        timezone_missing = not cycle.timezone or cycle.timezone.strip().upper() in ("", "UTC")
        deadline = self._aware(cycle.deadline_at)

        if a1_tuition and a1_living and not timezone_missing and deadline > now:
            return self._finish(
                cycle,
                VERIFIED_FULLY_FUNDED,
                VERIFIED,
                now,
                ["a1_full_tuition_and_living_support"],
            )

        if a1_tuition or a1_living:
            return self._finish(
                cycle,
                FUNDING_NEEDS_VERIFICATION,
                NEEDS_VERIFICATION,
                None,
                ["partial_a1_evidence"],
            )

        return self._finish(
            cycle,
            NOT_FULLY_FUNDED,
            REJECTED,
            None,
            ["not_fully_funded"],
        )

    @staticmethod
    def _is_true(value: object) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, dict):
            # A claim value object such as {"covered": true} or {"amount": n}.
            for key in ("covered", "value", "amount", "fully_funded", "eligible"):
                if key in value:
                    return VerificationService._is_true(value[key])
            return any(
                VerificationService._is_true(v)
                for v in value.values()
                if isinstance(v, (bool, int, float, str))
            )
        if isinstance(value, str):
            return value.strip().lower() in ("true", "yes", "full", "covered")
        if isinstance(value, (int, float)):
            return value > 0
        return False

    def _finish(
        self,
        cycle: ScholarshipCycle,
        funding_status: str,
        verified_status: str,
        verified_at: datetime | None,
        reasons: list[str],
    ) -> VerificationOutcome:
        cycle.funding_status = funding_status
        cycle.verified_status = verified_status
        cycle.verified_at = verified_at if verified_status == VERIFIED else None
        cycle.last_checked_at = datetime.now(UTC)
        cycle.revision += 1
        self._session.flush()
        return VerificationOutcome(
            cycle_id=cycle.id,
            funding_status=funding_status,
            verified_status=verified_status,
            verified_at=cycle.verified_at,
            reasons=reasons,
        )

    def register_source(
        self,
        *,
        cycle_id: uuid.UUID,
        url: str,
        official: bool,
        content: str,
    ) -> ScholarshipSource:
        """Store a fetched source snapshot with its content hash."""
        cycle = self._get_cycle(cycle_id)
        source = ScholarshipSource(
            cycle_id=cycle.id,
            url=url,
            official=official,
            fetched_at=datetime.now(UTC),
            content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
            snapshot_key=f"snapshot/{cycle.id}/{url}",
            content=content,
        )
        self._session.add(source)
        self._session.flush()
        return source

    def add_claim(
        self,
        *,
        cycle_id: uuid.UUID,
        source_id: uuid.UUID,
        kind: str,
        value: dict[str, object],
        quote: str,
    ) -> ScholarshipClaim:
        """Store an evidence-backed claim; quotes must be non-blank."""
        if not quote.strip():
            raise ProblemException(422, "quote_blank", "Evidence quote must not be blank.")
        cycle = self._get_cycle(cycle_id)
        claim = ScholarshipClaim(
            cycle_id=cycle.id,
            source_id=source_id,
            kind=kind,
            value=value,
            quote=quote,
        )
        self._session.add(claim)
        self._session.flush()
        return claim

    def review_for(self, cycle: ScholarshipCycle) -> list[dict[str, object]]:
        """Return open verification reviews for a cycle."""
        from scholar.modules.scholarships.infrastructure.models import VerificationReview

        reviews = list(
            self._session.scalars(
                select(VerificationReview)
                .where(VerificationReview.cycle_id == cycle.id)
                .order_by(VerificationReview.created_at.desc())
            )
        )
        return [
            {
                "id": str(review.id),
                "reason": review.reason,
                "status": review.status,
                "claim_id": str(review.claim_id) if review.claim_id else None,
            }
            for review in reviews
        ]

    def needs_reverification(self, cycle: ScholarshipCycle, now: datetime | None = None) -> bool:
        """Return True when a verified cycle is stale or past its re-check window."""
        now = now or datetime.now(UTC)
        if cycle.verified_status != VERIFIED or cycle.verified_at is None:
            return True
        return (now - cycle.verified_at) >= timedelta(days=DEFAULT_REVERIFY_DAYS)