"""Application bootstrap — wire infrastructure from settings."""

from __future__ import annotations

from dataclasses import dataclass

from src.core.auth import DefaultPermissionChecker, JWTAuthenticator
from src.core.config import Settings
from src.core.health import PlatformHealthChecker
from src.core.metrics import PrometheusMeter
from src.core.prompt_guard import DefaultPromptGuard
from src.core.tracing import OpenTelemetryTracer
from src.infrastructure.db import AsyncDatabaseSessionFactory, Base
from src.infrastructure.queue import ArqTaskQueue
from src.infrastructure.redis import RedisClientImpl
from src.llm.circuit_breaker import RedisCircuitBreaker
from src.llm.litellm_provider import LiteLLMProvider
from src.llm.retry import ExponentialRetryPolicy


@dataclass
class InfrastructureContainer:
    """Holds wired infrastructure components for dependency injection."""

    settings: Settings
    db_factory: AsyncDatabaseSessionFactory
    redis: RedisClientImpl
    task_queue: ArqTaskQueue
    llm_provider: LiteLLMProvider
    authenticator: JWTAuthenticator
    permission_checker: DefaultPermissionChecker
    prompt_guard: DefaultPromptGuard
    tracer: OpenTelemetryTracer
    meter: PrometheusMeter
    health_checker: PlatformHealthChecker

    async def startup(self) -> None:
        """Initialize connections and database schema."""
        async with self.db_factory.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await self.task_queue.connect()

    async def shutdown(self) -> None:
        """Release all infrastructure resources."""
        await self.task_queue.close()
        await self.redis.close()
        await self.db_factory.dispose()


async def create_infrastructure(settings: Settings) -> InfrastructureContainer:
    """Create and wire all infrastructure components from settings."""
    db_factory = AsyncDatabaseSessionFactory(settings)
    redis = await RedisClientImpl.from_settings(settings)
    retry_policy = ExponentialRetryPolicy(
        max_attempts=settings.llm_retry_max_attempts,
        base_delay=settings.llm_retry_base_delay,
    )
    circuit_breaker = RedisCircuitBreaker(
        redis=redis,
        threshold=settings.llm_circuit_breaker_threshold,
        timeout_seconds=settings.llm_circuit_breaker_timeout,
    )
    llm_provider = LiteLLMProvider(
        settings=settings,
        retry_policy=retry_policy,
        circuit_breaker=circuit_breaker,
    )
    task_queue = ArqTaskQueue(
        db_factory=db_factory,
        arq_redis_url=settings.arq_redis_url,
        job_timeout=settings.arq_job_timeout,
    )
    authenticator = JWTAuthenticator(settings)
    health_checker = PlatformHealthChecker(db_factory=db_factory, redis=redis)

    return InfrastructureContainer(
        settings=settings,
        db_factory=db_factory,
        redis=redis,
        task_queue=task_queue,
        llm_provider=llm_provider,
        authenticator=authenticator,
        permission_checker=DefaultPermissionChecker(),
        prompt_guard=DefaultPromptGuard(),
        tracer=OpenTelemetryTracer(settings),
        meter=PrometheusMeter(),
        health_checker=health_checker,
    )
