"""ARQ worker entry point for background task processing."""

from __future__ import annotations

import asyncio

from arq import run_worker

from src.core.config import get_settings
from src.infrastructure.bootstrap import create_infrastructure
from src.infrastructure.queue.worker import create_worker_settings
from src.service.container import create_services


async def _bootstrap():
    settings = get_settings()
    infra = await create_infrastructure(settings)
    await infra.startup()
    create_services(infra)
    return settings, infra


def main() -> None:
    """Start the ARQ worker process."""
    settings, infra = asyncio.run(_bootstrap())
    worker_settings = create_worker_settings(settings, infra.task_queue)
    asyncio.run(run_worker(worker_settings))


if __name__ == "__main__":
    main()
