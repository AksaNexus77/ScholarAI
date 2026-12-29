"""Persisted AI workflow, task, and append-only log models."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from scholar.core.db import (
    Base,
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    json_type,
)


class AgentWorkflow(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A persisted user-owned AI workflow."""

    __tablename__ = "agent_workflows"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'waiting_human', 'succeeded', "
            "'failed', 'cancelled')",
            name="status_valid",
        ),
        UniqueConstraint("user_id", "idempotency_key"),
        UniqueConstraint("id", "user_id"),
        Index("ix_agent_workflows_status_created", "status", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'queued'")
    )
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    untrusted_context: Mapped[str | None] = mapped_column(Text, nullable=True)
    tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), nullable=False, server_default=text("0")
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AgentTask(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One agent step in a workflow."""

    __tablename__ = "agent_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'waiting_human', 'succeeded', "
            "'failed', 'cancelled')",
            name="status_valid",
        ),
        UniqueConstraint("workflow_id", "idempotency_key"),
        UniqueConstraint("id", "user_id"),
        ForeignKeyConstraint(
            ["workflow_id", "user_id"],
            ["agent_workflows.id", "agent_workflows.user_id"],
            ondelete="CASCADE",
        ),
        Index("ix_agent_tasks_status_created", "status", "created_at"),
    )

    workflow_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    agent: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'queued'")
    )
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    input: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    step_index: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), nullable=False, server_default=text("0")
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AgentLog(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only structured log for one agent task."""

    __tablename__ = "agent_logs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["task_id", "user_id"],
            ["agent_tasks.id", "agent_tasks.user_id"],
            ondelete="CASCADE",
        ),
        Index("ix_agent_logs_task_created", "task_id", "created_at"),
    )

    task_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    level: Mapped[str] = mapped_column(Text, nullable=False)
    event: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[dict[str, object]] = mapped_column(
        json_type(), nullable=False, server_default=text("'{}'")
    )
    tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    cost: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), nullable=False, server_default=text("0")
    )
