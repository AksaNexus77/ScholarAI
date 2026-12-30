"""AI orchestration routes (Model 15).

Students start bounded workflows and read their status/logs. Workflows are
idempotent, permission-scoped, and auditable. Hard decisions remain
deterministic; this layer only orchestrates tools and never fabricates facts.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from scholar.core.db import get_db_session
from scholar.modules.ai.api.schemas import (
    WorkflowListItem,
    WorkflowStartRequest,
    WorkflowStatusResponse,
)
from scholar.modules.ai.application.orchestrator import OrchestrationService, StepSpec
from scholar.modules.ai.infrastructure.models import AgentLog, AgentTask, AgentWorkflow
from scholar.modules.identity.public import (
    CurrentUser,
    get_current_user,
    require_csrf,
)

router = APIRouter(tags=["ai"])
DB_SESSION_DEP = Annotated[Session, Depends(get_db_session)]
CURRENT_USER_DEP = Annotated[CurrentUser, Depends(get_current_user)]
CSRF_DEP = Annotated[None, Depends(require_csrf)]


def _orchestrator(request: Request, session: Session) -> OrchestrationService:
    provider = getattr(request.app.state, "ai_provider", None)
    return OrchestrationService(session, provider=provider)


def _to_status(workflow: AgentWorkflow, steps: list[AgentTask]) -> WorkflowStatusResponse:
    return WorkflowStatusResponse(
        workflow_id=workflow.id,
        kind=workflow.kind,
        status=workflow.status,
        steps=[
            {
                "task_id": task.id,
                "agent": task.agent,
                "ok": task.status == "succeeded",
                "error": task.error,
            }
            for task in steps
        ],
        tokens=workflow.tokens,
    )


@router.post("/workflows", response_model=WorkflowStatusResponse, status_code=202)
async def start_workflow(
    payload: WorkflowStartRequest,
    request: Request,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    csrf: CSRF_DEP,
) -> WorkflowStatusResponse:
    """Start an idempotent workflow (202). Replays return the original result."""
    steps = [
        StepSpec(
            agent=step.agent,
            tool=step.tool,
            permission=step.permission,
            input=step.input,
        )
        for step in payload.steps
    ]
    orchestrator = _orchestrator(request, session)
    workflow = orchestrator.start_workflow(
        user_id=current_user.id,
        kind=payload.kind,
        idempotency_key=payload.idempotency_key,
        steps=steps,
        untrusted_context=payload.untrusted_context,
    )
    session.flush()
    orchestrator.run(workflow.id)
    session.commit()
    tasks = list(
        session.scalars(
            select(AgentTask)
            .where(AgentTask.workflow_id == workflow.id)
            .order_by(AgentTask.step_index, AgentTask.id)
        )
    )
    return _to_status(workflow, tasks)


@router.get("/workflows/{workflow_id}", response_model=WorkflowStatusResponse)
async def get_workflow(
    workflow_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> WorkflowStatusResponse:
    """Return a workflow's status and steps (owner only)."""
    orchestrator = OrchestrationService(session)
    workflow = orchestrator.get(workflow_id, current_user.id)
    if workflow is None:
        from scholar.core.errors import ProblemException

        raise ProblemException(404, "workflow_not_found", "Workflow not found.")
    tasks = list(
        session.scalars(
            select(AgentTask)
            .where(AgentTask.workflow_id == workflow_id)
            .order_by(AgentTask.step_index, AgentTask.id)
        )
    )
    return _to_status(workflow, tasks)


@router.get("/workflows", response_model=list[WorkflowListItem])
async def list_workflows(
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[WorkflowListItem]:
    """List the student's workflows (newest first)."""
    workflows = list(
        session.scalars(
            select(AgentWorkflow)
            .where(AgentWorkflow.user_id == current_user.id)
            .order_by(AgentWorkflow.created_at.desc())
            .limit(limit)
        )
    )
    return [
        WorkflowListItem(
            workflow_id=w.id,
            kind=w.kind,
            status=w.status,
            idempotency_key=w.idempotency_key,
            tokens=w.tokens,
        )
        for w in workflows
    ]


@router.get("/workflows/{workflow_id}/logs")
async def get_logs(
    workflow_id: UUID,
    session: DB_SESSION_DEP,
    current_user: CURRENT_USER_DEP,
) -> dict[str, object]:
    """Return the audit logs for one of the student's workflows (no secrets)."""
    workflow = session.scalar(
        select(AgentWorkflow).where(
            AgentWorkflow.id == workflow_id,
            AgentWorkflow.user_id == current_user.id,
        )
    )
    if workflow is None:
        from scholar.core.errors import ProblemException

        raise ProblemException(404, "workflow_not_found", "Workflow not found.")
    tasks = list(session.scalars(select(AgentTask).where(AgentTask.workflow_id == workflow_id)))
    task_ids = [t.id for t in tasks]
    logs = (
        list(
            session.scalars(
                select(AgentLog).where(AgentLog.task_id.in_(task_ids)).order_by(AgentLog.created_at)
            )
        )
        if task_ids
        else []
    )
    return {
        "workflow_id": str(workflow_id),
        "logs": [
            {
                "task_id": str(log.task_id),
                "attempt": log.attempt,
                "level": log.level,
                "event": log.event,
                "data": log.data,
            }
            for log in logs
        ],
    }
