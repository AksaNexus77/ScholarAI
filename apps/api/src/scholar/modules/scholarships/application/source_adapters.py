"""Controlled, mockable source adapters for scholarship discovery (Model 11).

Adapters return candidate drafts only; validation, official-domain checks,
filtering, budget enforcement, and persistence stay in ``DiscoveryService``.
The fixture adapter is deterministic and never touches the network.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol
from urllib.parse import urlparse


@dataclass(frozen=True)
class CandidateDraft:
    """A candidate extracted (by a worker/adapter) from an official source."""

    title: str
    url: str
    source_type: str = "other"
    country: str | None = None
    degree_level: str = "unknown"
    funding_status: str = "unverified"

    @property
    def domain(self) -> str:
        """Extract the hostname from the candidate URL."""
        return (urlparse(self.url).hostname or "").lower().rstrip(".")


@dataclass(frozen=True)
class SourceFailure:
    """An adapter-reported fetch or extraction failure."""

    reason_code: str
    message: str
    title: str | None = None
    url: str | None = None


@dataclass(frozen=True)
class SourceQuery:
    """Bounded scope handed to a source adapter for one run."""

    run_id: uuid.UUID
    query: str | None = None
    field_ids: tuple[str, ...] = ()
    countries: tuple[str, ...] = ()
    budget: int = 25


@dataclass(frozen=True)
class SourceAdapterResult:
    """Candidates and failures returned by an adapter fetch."""

    candidates: list[CandidateDraft] = field(default_factory=list)
    failures: list[SourceFailure] = field(default_factory=list)


class SourceAdapter(Protocol):
    """Mockable source adapter contract; implementations must not scrape freely."""

    name: str

    def fetch(self, query: SourceQuery) -> SourceAdapterResult:
        """Return bounded candidates and failures for the supplied query."""


class FixtureSourceAdapter:
    """Deterministic adapter backed by supplied fixtures (no network access)."""

    name = "fixture"

    def __init__(
        self,
        candidates: Iterable[CandidateDraft] = (),
        failures: Iterable[SourceFailure] = (),
        *,
        name: str = "fixture",
    ) -> None:
        self.candidates: Sequence[CandidateDraft] = tuple(candidates)
        self.failures: Sequence[SourceFailure] = tuple(failures)
        self.name = name

    def fetch(self, query: SourceQuery) -> SourceAdapterResult:
        """Filter fixture candidates by optional query and country scope."""
        needle = (query.query or "").strip().lower()
        countries = {value.strip().lower() for value in query.countries if value.strip()}
        candidates: list[CandidateDraft] = []
        for draft in self.candidates:
            if needle and needle not in draft.title.lower():
                continue
            if countries and (draft.country or "").strip().lower() not in countries:
                continue
            candidates.append(draft)
        return SourceAdapterResult(candidates=candidates, failures=list(self.failures))
