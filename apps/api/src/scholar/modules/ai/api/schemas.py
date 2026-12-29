"""Pydantic contracts for AI orchestration (Model 15)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

WorkflowStatus = Literal["queued", "running", "succeeded", "failed", "cancelled", "waiting_human"]


class StepIn(BaseModel):
    """A workflow step: an agent, its tool, and the required permission."""

    model_config = ConfigDict(extra="forbid")

    agent: str = Field(min_length=1, max_length=100)
    tool: str = Field(min_length=1, max_length=100)
    permission: Literal["research", "extract", "verify_assist", "explain", "none"]
    input: dict[str, object] = Field(default_factory=dict)


class WorkflowStartRequest(BaseModel):
    """Start a workflow for the authenticated student."""

    model_config = ConfigDict(extra="forbid")

    kind: str = Field(min_length=1, max_length=100)
    idempotency_key: str = Field(min_length=1, max_length=200)
    steps: list[StepIn] = Field(min_length=1, max_length=50)
    untrusted_context: str | None = Field(default=None, max_length=8000)


class StepResult(BaseModel):
    """Outcome of one orchestrated step."""

    task_id: uuid.UUID
    agent: str
    ok: bool
    error: str | None = None


class WorkflowStatusResponse(BaseModel):
    """Workflow status with per-step results."""

    workflow_id: uuid.UUID
    kind: str
    status: WorkflowStatus
    steps: list[StepResult]
    tokens: int


class WorkflowListItem(BaseModel):
    workflow_id: uuid.UUID
    kind: str
    status: WorkflowStatus
    idempotency_key: str
    tokens: int
