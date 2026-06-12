"""Agent API request and response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from src.infrastructure.queue import TaskStatus


class AgentRunRequest(BaseModel):
    """Request to execute an agent synchronously (SSE stream)."""

    message: str = Field(min_length=1, max_length=32000)
    session_id: str | None = Field(
        default=None,
        description="Existing session ID; auto-generated if omitted",
    )
    agent_type: str = Field(default="react", pattern="^(react|planner_executor|multi_agent)$")
    model: str | None = None
    tools: list[str] | None = Field(
        default=None,
        description="Tool names to enable; null for all permitted tools",
    )
    system_prompt: str | None = Field(default=None, max_length=8000)
    stream: bool = Field(default=True, description="Enable SSE streaming")
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentRunResponse(BaseModel):
    """Non-streaming agent run response."""

    run_id: UUID
    session_id: str
    answer: str
    iterations: int
    token_usage: dict[str, int] = Field(default_factory=dict)
    duration_ms: float = 0.0


class TaskSubmitRequest(BaseModel):
    """Request to submit an async agent task."""

    message: str = Field(min_length=1, max_length=32000)
    session_id: str | None = None
    agent_type: str = Field(default="react")
    model: str | None = None
    tools: list[str] | None = None
    system_prompt: str | None = None
    require_approval: bool = Field(
        default=False,
        description="Pause at approval gates for human review",
    )
    metadata: dict[str, Any] = Field(default_factory=dict)


class TaskResponse(BaseModel):
    """Background task status response."""

    id: UUID
    task_type: str
    status: TaskStatus
    result: dict[str, Any] | None = None
    error: str | None = None
    retry_count: int = 0
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class TaskApprovalRequest(BaseModel):
    """Human approval decision for a waiting task."""

    approved: bool
    comment: str | None = Field(default=None, max_length=2000)
