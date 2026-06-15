"""ARQ worker settings factory."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from arq.connections import RedisSettings

from src.core.config import Settings
from src.infrastructure.queue.arq_queue import ARQ_JOB_NAME, ArqTaskQueue


def create_worker_settings(
    settings: Settings,
    task_queue: ArqTaskQueue,
) -> type:
    """Build an ARQ WorkerSettings class bound to the given task queue."""

    async def execute_agent_task(ctx: dict[str, Any], task_id: str) -> dict[str, Any]:  # noqa: ARG001
        return await task_queue.execute_task(task_id)

    class WorkerSettings:
        """ARQ worker configuration."""

        functions: list[Callable[..., Any]] = [execute_agent_task]
        redis_settings = RedisSettings.from_dsn(settings.arq_redis_url)
        max_jobs = settings.arq_max_jobs
        job_timeout = settings.arq_job_timeout
        on_startup = staticmethod(lambda ctx: None)  # type: ignore[arg-type]
        on_shutdown = staticmethod(lambda ctx: None)  # type: ignore[arg-type]

    WorkerSettings.__name__ = "AgentPlatformWorkerSettings"
    return WorkerSettings
