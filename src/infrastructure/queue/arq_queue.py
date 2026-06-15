"""ARQ-backed async task queue with PostgreSQL persistence."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import TaskApprovalRequiredError, TaskNotFoundError
from src.infrastructure.db.models import AgentTaskModel
from src.infrastructure.db.session import AsyncDatabaseSessionFactory
from src.infrastructure.queue.types import (
    TaskDefinition,
    TaskHandler,
    TaskQueue,
    TaskRecord,
    TaskStatus,
)

ARQ_JOB_NAME = "execute_agent_task"


class ArqTaskQueue(TaskQueue):
    """Task queue combining PostgreSQL state with ARQ job execution."""

    def __init__(
        self,
        db_factory: AsyncDatabaseSessionFactory,
        arq_redis_url: str,
        *,
        job_timeout: int = 3600,
    ) -> None:
        self._db_factory = db_factory
        self._arq_redis_url = arq_redis_url
        self._job_timeout = job_timeout
        self._handlers: dict[str, TaskHandler] = {}
        self._pool: ArqRedis | None = None

    async def connect(self) -> None:
        """Initialize the ARQ Redis connection pool."""
        self._pool = await create_pool(RedisSettings.from_dsn(self._arq_redis_url))

    async def close(self) -> None:
        """Close the ARQ connection pool."""
        if self._pool is not None:
            await self._pool.aclose()
            self._pool = None

    def register_handler(self, task_type: str, handler: TaskHandler) -> None:
        """Register an async handler for a task type."""
        self._handlers[task_type] = handler

    async def enqueue(self, task: TaskDefinition) -> UUID:
        """Persist task and enqueue it for background execution."""
        task_id = uuid4()
        now = datetime.now(UTC)

        async with self._db_factory.session() as session:
            model = AgentTaskModel(
                id=task_id,
                task_type=task.task_type,
                status=TaskStatus.PENDING.value,
                payload=task.payload,
                max_retries=task.max_retries,
                tenant_id=task.tenant_id or "default",
                created_by=task.created_by,
                created_at=now,
                updated_at=now,
            )
            session.add(model)

        await self._enqueue_job(str(task_id))
        return task_id

    async def get_task(self, task_id: UUID) -> TaskRecord | None:
        """Retrieve task state from PostgreSQL."""
        async with self._db_factory.session() as session:
            model = await session.get(AgentTaskModel, task_id)
            if model is None:
                return None
            return self._to_record(model)

    async def cancel_task(self, task_id: UUID) -> bool:
        """Cancel a pending or paused task."""
        async with self._db_factory.session() as session:
            model = await session.get(AgentTaskModel, task_id)
            if model is None:
                return False
            if model.status in {
                TaskStatus.COMPLETED.value,
                TaskStatus.CANCELLED.value,
            }:
                return False
            model.status = TaskStatus.CANCELLED.value
            model.updated_at = datetime.now(UTC)
            model.completed_at = datetime.now(UTC)
            return True

    async def approve_task(
        self,
        task_id: UUID,
        *,
        approved: bool,
        comment: str | None = None,
    ) -> TaskRecord:
        """Process human approval and resume or cancel the task."""
        async with self._db_factory.session() as session:
            model = await self._get_model_or_raise(session, task_id)
            if model.status != TaskStatus.WAITING_APPROVAL.value:
                raise TaskApprovalRequiredError(
                    f"Task {task_id} is not waiting for approval",
                    details={"status": model.status},
                )

            if approved:
                model.status = TaskStatus.RUNNING.value
                model.updated_at = datetime.now(UTC)
                if comment:
                    model.payload = {**model.payload, "approval_comment": comment}
            else:
                model.status = TaskStatus.CANCELLED.value
                model.updated_at = datetime.now(UTC)
                model.completed_at = datetime.now(UTC)
                if comment:
                    model.payload = {**model.payload, "rejection_comment": comment}
                return self._to_record(model)

        if approved:
            await self._enqueue_job(str(task_id))
        record = await self.get_task(task_id)
        if record is None:
            raise TaskNotFoundError(f"Task {task_id} not found")
        return record

    async def resume_task(self, task_id: UUID) -> TaskRecord:
        """Resume a paused task from its checkpoint."""
        async with self._db_factory.session() as session:
            model = await self._get_model_or_raise(session, task_id)
            if model.status != TaskStatus.PAUSED.value:
                raise TaskApprovalRequiredError(
                    f"Task {task_id} is not paused",
                    details={"status": model.status},
                )
            model.status = TaskStatus.RUNNING.value
            model.updated_at = datetime.now(UTC)

        await self._enqueue_job(str(task_id))
        record = await self.get_task(task_id)
        if record is None:
            raise TaskNotFoundError(f"Task {task_id} not found")
        return record

    async def execute_task(self, task_id: str) -> dict[str, Any]:
        """ARQ worker entrypoint — run the registered handler."""
        uid = UUID(task_id)
        async with self._db_factory.session() as session:
            model = await self._get_model_or_raise(session, uid)
            handler = self._handlers.get(model.task_type)
            if handler is None:
                model.status = TaskStatus.FAILED.value
                model.error = f"No handler registered for task type: {model.task_type}"
                model.completed_at = datetime.now(UTC)
                model.updated_at = datetime.now(UTC)
                return {"error": model.error}

            model.status = TaskStatus.RUNNING.value
            model.started_at = model.started_at or datetime.now(UTC)
            model.updated_at = datetime.now(UTC)

        try:
            record = await self.get_task(uid)
            if record is None:
                raise TaskNotFoundError(f"Task {uid} not found")
            result = await handler(record)
            await self._mark_completed(uid, result if isinstance(result, dict) else {"result": result})
            return result if isinstance(result, dict) else {"result": result}
        except Exception as exc:
            await self._mark_failed(uid, str(exc))
            raise

    async def _mark_completed(self, task_id: UUID, result: dict[str, Any]) -> None:
        async with self._db_factory.session() as session:
            model = await session.get(AgentTaskModel, task_id)
            if model is None:
                return
            model.status = TaskStatus.COMPLETED.value
            model.result = result
            model.completed_at = datetime.now(UTC)
            model.updated_at = datetime.now(UTC)

    async def _mark_failed(self, task_id: UUID, error: str) -> None:
        async with self._db_factory.session() as session:
            model = await session.get(AgentTaskModel, task_id)
            if model is None:
                return
            model.retry_count += 1
            if model.retry_count < model.max_retries:
                model.status = TaskStatus.PENDING.value
                await self._enqueue_job(str(task_id))
            else:
                model.status = TaskStatus.FAILED.value
                model.completed_at = datetime.now(UTC)
            model.error = error
            model.updated_at = datetime.now(UTC)

    async def _enqueue_job(self, task_id: str) -> None:
        if self._pool is None:
            await self.connect()
        assert self._pool is not None
        await self._pool.enqueue_job(
            ARQ_JOB_NAME,
            task_id,
            _job_id=task_id,
            _timeout=self._job_timeout,
        )

    async def _get_model_or_raise(self, session: AsyncSession, task_id: UUID) -> AgentTaskModel:
        model = await session.get(AgentTaskModel, task_id)
        if model is None:
            raise TaskNotFoundError(f"Task {task_id} not found")
        return model

    def _to_record(self, model: AgentTaskModel) -> TaskRecord:
        return TaskRecord(
            id=model.id,
            task_type=model.task_type,
            status=TaskStatus(model.status),
            payload=model.payload,
            result=model.result,
            error=model.error,
            retry_count=model.retry_count,
            max_retries=model.max_retries,
            checkpoint=model.checkpoint,
            tenant_id=model.tenant_id,
            created_by=model.created_by,
            created_at=model.created_at,
            updated_at=model.updated_at,
            started_at=model.started_at,
            completed_at=model.completed_at,
        )

    @staticmethod
    def serialize_checkpoint(checkpoint: dict[str, Any]) -> str:
        """Serialize a LangGraph checkpoint to JSON."""
        return json.dumps(checkpoint, default=str)
