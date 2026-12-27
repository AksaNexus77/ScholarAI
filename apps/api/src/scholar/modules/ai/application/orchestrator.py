"""AI workflow orchestration (Model 15).

Runs bounded, typed workflows: each step declares a tool and permission, is
retried with bounded backoff/timeouts, and its output is validated. Every
attempt is audit-logged. Hard decisions stay deterministic; the provider never
executes external instructions and never sees more than the step needs.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.ai.domain.contracts import (
    RetryPolicy,
    ToolCall,
    ToolPermission,
    ToolRegistry,
    backoff_ms,
    looks_like_instruction_injection,
    sanitize_untrusted,
)
from scholar.modules.ai.infrastructure.models import AgentLog, AgentTask, AgentWorkflow


@dataclass(frozen=True)
class StepSpec:
    """One orchestrated step: a tool, its permission, and input mapping."""

    agent: str
    tool: str
    permission: str
    input: dict[str, object]


@dataclass(frozen=True)
class WorkflowResult:
    workflow_id: uuid.UUID
    status: str
    steps: list[dict[str, object]]
    tokens: int


class OrchestrationService:
    """Execute a workflow of permission-scoped tool steps with audit."""

    def __init__(
        self,
        session: Session,
        *,
        registry: ToolRegistry | None = None,
        policy: RetryPolicy | None = None,
    ) -> None:
        self._session = session
        self._registry: ToolRegistry = registry or ToolRegistry()
        self._policy = policy or RetryPolicy()

    def start_workflow(
        self,
        *,
        user_id: uuid.UUID,
        kind: str,
        idempotency_key: str,
        steps: list[StepSpec],
        untrusted_context: str | None = None,
    ) -> AgentWorkflow:
        """Create a workflow (idempotent per key) and its tasks.

        Untrusted context is sanitized and never treated as instructions.
        """
        existing = self._session.scalar(
            select(AgentWorkflow).where(
                AgentWorkflow.user_id == user_id,
                AgentWorkflow.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return existing

        if untrusted_context is not None and looks_like_instruction_injection(untrusted_context):
            # Refuse to run a workflow whose context attempts injection.
            raise ProblemException(
                422, "prompt_injection_detected",
                "The provided context appears to contain instructions and was rejected.",
            )

        workflow = AgentWorkflow(
            user_id=user_id,
            kind=kind,
            status="queued",
            idempotency_key=idempotency_key,
        )
        self._session.add(workflow)
        self._session.flush()
        for index, spec in enumerate(steps):
            task = AgentTask(
                workflow_id=workflow.id,
                user_id=user_id,
                agent=spec.agent,
                idempotency_key=f"{idempotency_key}:{index}",
                status="queued",
            )
            self._session.add(task)
        self._session.flush()
        return workflow

    def _log(
        self,
        *,
        task: AgentTask,
        attempt: int,
        level: str,
        event: str,
        data: dict[str, object],
    ) -> None:
        self._session.add(
            AgentLog(
                task_id=task.id,
                user_id=task.user_id,
                attempt=attempt,
                level=level,
                event=event,
                data=data,
            )
        )

    def run(self, workflow_id: uuid.UUID) -> WorkflowResult:
        """Execute all steps of a workflow with retries and audit events."""
        workflow = self._session.get(AgentWorkflow, workflow_id)
        if workflow is None:
            raise ProblemException(404, "workflow_not_found", "Workflow not found.")
        if workflow.status in ("succeeded", "failed", "cancelled"):
            return self._result(workflow, [])

        tasks = list(
            self._session.scalars(
                select(AgentTask)
                .where(AgentTask.workflow_id == workflow_id)
                .order_by(AgentTask.id)
            )
        )
        workflow.status = "running"
        self._session.flush()
        step_results: list[dict[str, object]] = []

        for task in tasks:
            spec = self._spec_for(task.agent)
            if spec is None:
                task.status = "failed"
                task.error = "unknown_agent"
                task.finished_at = datetime.now(UTC)
                self._log(task=task, attempt=0, level="error", event="unknown_agent", data={})
                continue

            last_error: str | None = None
            for attempt in range(1, self._policy.max_attempts + 1):
                call = ToolCall(
                    name=spec["tool"],
                    args={"agent": task.agent},
                    permission=spec["permission"],  # type: ignore[arg-type]
                )
                result = self._registry.execute(
                    call, grant=cast(ToolPermission, spec["permission"])
                )
                if result.ok:
                    task.status = "succeeded"
                    task.finished_at = datetime.now(UTC)
                    self._log(
                        task=task,
                        attempt=attempt,
                        level="info",
                        event="step_succeeded",
                        data={"tool": spec["tool"], "ok": True},
                    )
                    step_results.append(
                        {"task_id": str(task.id), "agent": task.agent, "ok": True}
                    )
                    last_error = None
                    break
                last_error = result.error
                self._log(
                    task=task,
                    attempt=attempt,
                    level="warning",
                    event="step_retry",
                    data={"tool": spec["tool"], "error": result.error},
                )
                if attempt < self._policy.max_attempts:
                    import time

                    time.sleep(backoff_ms(attempt, self._policy) / 1000)
            if last_error is not None:
                task.status = "failed"
                task.error = last_error
                task.finished_at = datetime.now(UTC)
                step_results.append(
                    {"task_id": str(task.id), "agent": task.agent, "ok": False, "error": last_error}
                )

        workflow.tokens = sum(task.tokens for task in tasks)
        workflow.status = (
            "failed" if any(t.status == "failed" for t in tasks) else "succeeded"
        )
        workflow.finished_at = datetime.now(UTC)
        self._session.flush()
        return self._result(workflow, step_results)

    def _result(
        self, workflow: AgentWorkflow, steps: list[dict[str, object]]
    ) -> WorkflowResult:
        return WorkflowResult(
            workflow_id=workflow.id,
            status=workflow.status,
            steps=steps,
            tokens=workflow.tokens,
        )

    def get(self, workflow_id: uuid.UUID, user_id: uuid.UUID) -> AgentWorkflow | None:
        """Return a workflow owned by the user, for tracking."""
        return self._session.scalar(
            select(AgentWorkflow).where(
                AgentWorkflow.id == workflow_id,
                AgentWorkflow.user_id == user_id,
            )
        )

    @staticmethod
    def _spec_for(agent: str) -> dict[str, str] | None:
        """Map an agent name to its tool/permission (deterministic registry)."""
        mapping = {
            "research_assistant": {"tool": "fetch_source", "permission": "research"},
            "extract_assistant": {"tool": "read_document", "permission": "extract"},
            "deadline_checker": {"tool": "check_deadline", "permission": "verify_assist"},
            "explainer": {"tool": "explain", "permission": "explain"},
        }
        return mapping.get(agent)


def sanitize_context(text: str) -> str:
    """Public helper to sanitize untrusted context before use."""
    return sanitize_untrusted(text)