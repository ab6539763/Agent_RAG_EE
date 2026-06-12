"""Task service interface for async agent task management."""

from __future__ import annotations

from abc import ABC, abstractmethod
from uuid import UUID

from src.api.schemas.agent import TaskApprovalRequest, TaskResponse, TaskSubmitRequest


class TaskService(ABC):
    """Manages async agent tasks with approval workflow."""

    @abstractmethod
    async def submit(
        self,
        request: TaskSubmitRequest,
        user_id: str,
        tenant_id: str,
    ) -> TaskResponse:
        """Submit an async agent task for background execution."""
        ...

    @abstractmethod
    async def get_status(self, task_id: UUID, tenant_id: str) -> TaskResponse:
        """Get the current status of a task."""
        ...

    @abstractmethod
    async def approve(
        self,
        task_id: UUID,
        request: TaskApprovalRequest,
        tenant_id: str,
    ) -> TaskResponse:
        """Process a human approval decision."""
        ...

    @abstractmethod
    async def cancel(self, task_id: UUID, tenant_id: str) -> TaskResponse:
        """Cancel a pending or running task."""
        ...

    @abstractmethod
    async def resume(self, task_id: UUID, tenant_id: str) -> TaskResponse:
        """Resume a paused task from checkpoint."""
        ...
