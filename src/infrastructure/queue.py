"""Async task queue interface for background job processing."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from enum import StrEnum
from typing import Any, Callable, Coroutine
from uuid import UUID

from pydantic import BaseModel, Field


class TaskStatus(StrEnum):
    """Background task lifecycle states."""

    PENDING = "pending"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskPriority(StrEnum):
    """Task priority levels for queue ordering."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"


class TaskDefinition(BaseModel):
    """Definition of a background task to be enqueued."""

    task_type: str = Field(description="Registered handler name")
    payload: dict[str, Any] = Field(default_factory=dict)
    priority: TaskPriority = TaskPriority.NORMAL
    max_retries: int = 3
    timeout: int | None = Field(default=None, description="Timeout in seconds")
    tenant_id: str | None = None
    created_by: str | None = None


class TaskRecord(BaseModel):
    """Persisted task state for tracking and recovery."""

    id: UUID
    task_type: str
    status: TaskStatus
    payload: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None
    retry_count: int = 0
    max_retries: int = 3
    checkpoint: dict[str, Any] | None = Field(
        default=None,
        description="LangGraph checkpoint for resume",
    )
    tenant_id: str | None = None
    created_by: str | None = None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class ApprovalRequest(BaseModel):
    """Human-in-the-loop approval request attached to a task."""

    task_id: UUID
    action: str = Field(description="Action requiring approval")
    context: dict[str, Any] = Field(default_factory=dict)
    requested_at: datetime


# Type alias for async task handler functions
TaskHandler = Callable[..., Coroutine[Any, Any, Any]]


class TaskQueue(ABC):
    """Abstract async task queue (ARQ implementation in Phase 2)."""

    @abstractmethod
    async def enqueue(self, task: TaskDefinition) -> UUID:
        """Submit a task for background execution. Returns task ID."""
        ...

    @abstractmethod
    async def get_task(self, task_id: UUID) -> TaskRecord | None:
        """Retrieve task state by ID."""
        ...

    @abstractmethod
    async def cancel_task(self, task_id: UUID) -> bool:
        """Cancel a pending or running task."""
        ...

    @abstractmethod
    async def approve_task(self, task_id: UUID, *, approved: bool, comment: str | None = None) -> TaskRecord:
        """Process a human approval decision for a waiting task."""
        ...

    @abstractmethod
    async def resume_task(self, task_id: UUID) -> TaskRecord:
        """Resume a paused task from its last checkpoint."""
        ...

    @abstractmethod
    def register_handler(self, task_type: str, handler: TaskHandler) -> None:
        """Register an async handler function for a task type."""
        ...
