"""Pydantic contracts for the dashboard aggregation (Model 19)."""

from __future__ import annotations

from pydantic import BaseModel


class OverviewResponse(BaseModel):
    profile: dict[str, object]
    counts: dict[str, int]
    unread_notifications: int
    recent_notifications: list[dict[str, object]]


class MatchesResponse(BaseModel):
    matches: list[dict[str, object]]
    count: int


class ApplicationsResponse(BaseModel):
    applications: list[dict[str, object]]
    count: int


class NotificationsResponse(BaseModel):
    items: list[dict[str, object]]
    total: int


class AgentActivityResponse(BaseModel):
    workflows: list[dict[str, object]]
    count: int


class BrowserConnectionResponse(BaseModel):
    connected: bool
    id: str | None = None
    last_seen_at: str | None = None