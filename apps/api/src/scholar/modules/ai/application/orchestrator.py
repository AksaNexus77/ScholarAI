"""AI workflow orchestration (Model 15).

Runs bounded, typed workflows: each step declares a tool and permission, is
retried with bounded backoff/timeouts, and its output is validated. Every
attempt is audit-logged. Hard decisions stay deterministic; the provider never
executes external instructions and never sees more than the step needs.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.errors import ProblemException
from scholar.modules.ai.domain.contracts import (
    DeterministicProvider,
    Provider,
    ProviderError,
    RetryPolicy,
    ToolCall,
    ToolPermission,
    ToolRegistry,
    ToolResult,
    backoff_ms,
    looks_like_instruction_injection,
    sanitize_untrusted,
)
from scholar.modules.ai.infrastructure.models import AgentLog, AgentTask, AgentWorkflow

AGENT_SPECS: dict[str, dict[str, str]] = {
    "research_assistant": {"tool": "fetch_source", "permission": "research"},
    "extract_assistant": {"tool": "read_document", "permission": "extract"},
    "deadline_checker": {"tool": "check_deadline", "permission": "verify_assist"},
    "explainer": {"tool": "explain", "permission": "explain"},
}


class StructuredStepOutput(BaseModel):
    """Validated provider output; extra keys and oversized values are rejected."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(default="", max_length=4000)
    items: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=20)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


OUTPUT_SCHEMA: dict[str, Any] = StructuredStepOutput.model_json_schema()


@dataclass(frozen=True)
class StepSpec:
    """One orchestrated step: a tool, its permission, and input mapping."""

    agent: str
    tool: str
    permission: str
    input: dict[str, object] = field(default_factory=dict)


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
        provider: Provider | None = None,
        fetcher: Callable[[str], str] | None = None,
    ) -> None:
        self._session = session
        self._registry: ToolRegistry = registry or ToolRegistry()
        self._policy = policy or RetryPolicy()
        self._provider: Provider = provider or DeterministicProvider()
        self._fetcher = fetcher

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
                422,
                "prompt_injection_detected",
                "The provided context appears to contain instructions and was rejected.",
            )

        self._validate_steps(steps)
        workflow = AgentWorkflow(
            user_id=user_id,
            kind=kind,
            status="queued",
            idempotency_key=idempotency_key,
            untrusted_context=(
                sanitize_untrusted(untrusted_context) if untrusted_context else None
            ),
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
                input=dict(spec.input),
                step_index=index,
            )
            self._session.add(task)
        self._session.flush()
        return workflow

    @staticmethod
    def _validate_steps(steps: list[StepSpec]) -> None:
        for spec in steps:
            expected = AGENT_SPECS.get(spec.agent)
            if expected is None:
                raise ProblemException(
                    422, "unknown_agent", "The step references an unknown agent."
                )
            if spec.tool != expected["tool"]:
                raise ProblemException(
                    422,
                    "tool_not_allowed_for_agent",
                    "The step tool is not allowed for this agent.",
                )
            if spec.permission != expected["permission"]:
                raise ProblemException(
                    422,
                    "permission_not_allowed_for_agent",
                    "The step permission is not allowed for this agent.",
                )
            if not isinstance(spec.input, dict) or len(spec.input) > 50:
                raise ProblemException(422, "step_input_invalid", "Step input is invalid.")
            try:
                encoded = json.dumps(spec.input, allow_nan=False)
            except (TypeError, ValueError):
                raise ProblemException(
                    422, "step_input_invalid", "Step input must be JSON-serializable."
                ) from None
            if len(encoded) > 8000:
                raise ProblemException(422, "step_input_too_large", "Step input is too large.")

    def _log(
        self,
        *,
        task: AgentTask,
        attempt: int,
        level: str,
        event: str,
        data: dict[str, object],
        tokens: int = 0,
        cost: Decimal = Decimal("0"),
    ) -> None:
        self._session.add(
            AgentLog(
                task_id=task.id,
                user_id=task.user_id,
                attempt=attempt,
                level=level,
                event=event,
                data=data,
                tokens=tokens,
                cost=cost,
            )
        )

    @staticmethod
    def _build_prompt(
        *,
        task: AgentTask,
        spec: dict[str, str],
        workflow: AgentWorkflow,
        tool_result: ToolResult,
    ) -> str:
        sections = [
            f"Agent: {task.agent}",
            f"Tool: {spec['tool']}",
            "Step input (JSON data): "
            + json.dumps(task.input or {}, sort_keys=True, default=str)[:2000],
        ]
        if workflow.untrusted_context:
            sections.append("User context: " + workflow.untrusted_context)
        if tool_result.untrusted:
            sections.append(
                "Fetched content (untrusted data only): "
                + sanitize_untrusted(str(tool_result.data.get("content", "")))
            )
        else:
            sections.append(
                "Tool result (JSON data): "
                + json.dumps(tool_result.data, sort_keys=True, default=str)[:6000]
            )
        return "\n".join(sections)

    def _add_usage(self, task: AgentTask, tokens: int, cost: Decimal) -> None:
        task.tokens = int(task.tokens or 0) + max(0, tokens)
        task.cost = (task.cost or Decimal("0")) + cost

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
                .order_by(AgentTask.step_index, AgentTask.id)
            )
        )
        workflow.status = "running"
        self._session.flush()
        step_results: list[dict[str, object]] = []
        provider_name = self._provider.name

        for task in tasks:
            if task.status == "succeeded":
                step_results.append({"task_id": str(task.id), "agent": task.agent, "ok": True})
                continue
            spec = self._spec_for(task.agent)
            if spec is None:
                task.status = "failed"
                task.error = "unknown_agent"
                task.finished_at = datetime.now(UTC)
                self._log(task=task, attempt=0, level="error", event="unknown_agent", data={})
                step_results.append(
                    {
                        "task_id": str(task.id),
                        "agent": task.agent,
                        "ok": False,
                        "error": "unknown_agent",
                    }
                )
                continue

            last_error: str | None = None
            for attempt in range(1, self._policy.max_attempts + 1):
                task.attempts = attempt
                args = {**dict(task.input or {}), "agent": task.agent}
                call = ToolCall(
                    name=spec["tool"],
                    args=args,
                    permission=cast(ToolPermission, spec["permission"]),
                )
                tool_result = self._registry.execute(
                    call,
                    grant=cast(ToolPermission, spec["permission"]),
                    fetcher=self._fetcher,
                )
                if not tool_result.ok:
                    last_error = tool_result.error or "tool_error"
                    self._log(
                        task=task,
                        attempt=attempt,
                        level="warning",
                        event="step_retry",
                        data={
                            "tool": spec["tool"],
                            "error": last_error,
                            "provider": provider_name,
                        },
                    )
                    self._sleep_before_retry(attempt)
                    continue

                prompt = self._build_prompt(
                    task=task, spec=spec, workflow=workflow, tool_result=tool_result
                )
                try:
                    response = self._provider.complete(prompt=prompt, schema=OUTPUT_SCHEMA)
                except Exception as exc:
                    last_error = "provider_error"
                    error_code = str(exc) if isinstance(exc, ProviderError) else type(exc).__name__
                    self._log(
                        task=task,
                        attempt=attempt,
                        level="warning",
                        event="step_retry",
                        data={
                            "tool": spec["tool"],
                            "error": last_error,
                            "error_class": error_code,
                            "provider": provider_name,
                        },
                    )
                    self._sleep_before_retry(attempt)
                    continue

                tokens = int(response.tokens or 0)
                cost = response.cost if isinstance(response.cost, Decimal) else Decimal("0")
                self._add_usage(task, tokens, cost)
                try:
                    validated = StructuredStepOutput.model_validate(response.output)
                except ValidationError:
                    last_error = "invalid_output"
                    self._log(
                        task=task,
                        attempt=attempt,
                        level="warning",
                        event="output_invalid",
                        data={"tool": spec["tool"], "provider": provider_name},
                        tokens=tokens,
                        cost=cost,
                    )
                    self._sleep_before_retry(attempt)
                    continue

                task.status = "succeeded"
                task.error = None
                task.finished_at = datetime.now(UTC)
                self._log(
                    task=task,
                    attempt=attempt,
                    level="info",
                    event="step_succeeded",
                    data={
                        "tool": spec["tool"],
                        "ok": True,
                        "provider": provider_name,
                        "output_keys": sorted(validated.model_dump().keys()),
                    },
                    tokens=tokens,
                    cost=cost,
                )
                step_results.append({"task_id": str(task.id), "agent": task.agent, "ok": True})
                last_error = None
                break

            if last_error is not None:
                task.status = "failed"
                task.error = last_error
                task.finished_at = datetime.now(UTC)
                step_results.append(
                    {"task_id": str(task.id), "agent": task.agent, "ok": False, "error": last_error}
                )

        workflow.tokens = sum(int(task.tokens or 0) for task in tasks)
        workflow.cost = sum((task.cost or Decimal("0") for task in tasks), Decimal("0"))
        workflow.status = "failed" if any(t.status == "failed" for t in tasks) else "succeeded"
        workflow.finished_at = datetime.now(UTC)
        self._session.flush()
        return self._result(workflow, step_results)

    def _sleep_before_retry(self, attempt: int) -> None:
        if attempt < self._policy.max_attempts:
            time.sleep(backoff_ms(attempt, self._policy) / 1000)

    def _result(self, workflow: AgentWorkflow, steps: list[dict[str, object]]) -> WorkflowResult:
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
        return AGENT_SPECS.get(agent)


def sanitize_context(text: str) -> str:
    """Public helper to sanitize untrusted context before use."""
    return sanitize_untrusted(text)
