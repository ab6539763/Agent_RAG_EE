"""Default task service implementation."""

from __future__ import annotations

from uuid import UUID

from src.api.schemas.agent import (
    AgentRunRequest,
    TaskApprovalRequest,
    TaskResponse,
    TaskSubmitRequest,
)
from src.core.exceptions import TaskNotFoundError
from src.infrastructure.queue import TaskDefinition, TaskQueue, TaskRecord
from src.service.agent_service import AgentService
from src.service.task_service import TaskService

AGENT_TASK_TYPE = "agent_run"


class DefaultTaskService(TaskService):
    """Manages async agent tasks with approval workflow."""

    def __init__(
        self,
        task_queue: TaskQueue,
        agent_service: AgentService,
    ) -> None:
        self._task_queue = task_queue
        self._agent_service = agent_service

    def register_handlers(self) -> None:
        """Register background task handlers on the queue."""
        self._task_queue.register_handler(AGENT_TASK_TYPE, self._handle_agent_task)

    async def submit(
        self,
        request: TaskSubmitRequest,
        user_id: str,
        tenant_id: str,
    ) -> TaskResponse:
        task_id = await self._task_queue.enqueue(
            TaskDefinition(
                task_type=AGENT_TASK_TYPE,
                payload={
                    "message": request.message,
                    "session_id": request.session_id,
                    "agent_type": request.agent_type,
                    "model": request.model,
                    "tools": request.tools,
                    "system_prompt": request.system_prompt,
                    "require_approval": request.require_approval,
                    "metadata": request.metadata,
                    "user_id": user_id,
                },
                tenant_id=tenant_id,
                created_by=user_id,
            ),
        )
        record = await self._task_queue.get_task(task_id)
        if record is None:
            raise TaskNotFoundError(f"Task {task_id} not found after enqueue")
        return self._to_response(record)

    async def get_status(self, task_id: UUID, tenant_id: str) -> TaskResponse:
        record = await self._get_task_for_tenant(task_id, tenant_id)
        return self._to_response(record)

    async def approve(
        self,
        task_id: UUID,
        request: TaskApprovalRequest,
        tenant_id: str,
    ) -> TaskResponse:
        await self._get_task_for_tenant(task_id, tenant_id)
        record = await self._task_queue.approve_task(
            task_id,
            approved=request.approved,
            comment=request.comment,
        )
        return self._to_response(record)

    async def cancel(self, task_id: UUID, tenant_id: str) -> TaskResponse:
        await self._get_task_for_tenant(task_id, tenant_id)
        cancelled = await self._task_queue.cancel_task(task_id)
        if not cancelled:
            from src.core.exceptions import TaskError

            raise TaskError(f"Task {task_id} cannot be cancelled")
        record = await self._task_queue.get_task(task_id)
        if record is None:
            raise TaskNotFoundError(f"Task {task_id} not found")
        return self._to_response(record)

    async def resume(self, task_id: UUID, tenant_id: str) -> TaskResponse:
        await self._get_task_for_tenant(task_id, tenant_id)
        record = await self._task_queue.resume_task(task_id)
        return self._to_response(record)

    async def _handle_agent_task(self, record: TaskRecord) -> dict[str, object]:
        payload = record.payload
        run_request = AgentRunRequest(
            message=str(payload["message"]),
            session_id=payload.get("session_id"),
            agent_type=str(payload.get("agent_type", "react")),
            model=payload.get("model"),
            tools=payload.get("tools"),
            system_prompt=payload.get("system_prompt"),
            stream=False,
            metadata=payload.get("metadata") or {},
        )
        user_id = str(payload.get("user_id", record.created_by or "system"))
        tenant_id = record.tenant_id or "default"
        result = await self._agent_service.run(run_request, user_id, tenant_id)
        return {
            "run_id": str(result.run_id),
            "session_id": result.session_id,
            "answer": result.answer,
            "iterations": result.iterations,
            "token_usage": result.token_usage,
            "duration_ms": result.duration_ms,
        }

    async def _get_task_for_tenant(self, task_id: UUID, tenant_id: str) -> TaskRecord:
        record = await self._task_queue.get_task(task_id)
        if record is None:
            raise TaskNotFoundError(f"Task {task_id} not found")
        if record.tenant_id and record.tenant_id != tenant_id:
            raise TaskNotFoundError(f"Task {task_id} not found")
        return record

    @staticmethod
    def _to_response(record: TaskRecord) -> TaskResponse:
        return TaskResponse(
            id=record.id,
            task_type=record.task_type,
            status=record.status,
            result=record.result,
            error=record.error,
            retry_count=record.retry_count,
            created_at=record.created_at,
            updated_at=record.updated_at,
            started_at=record.started_at,
            completed_at=record.completed_at,
        )
