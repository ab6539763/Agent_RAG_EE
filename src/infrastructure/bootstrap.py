"""Application bootstrap — wire infrastructure from settings."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text

from src.agents.factory import DefaultAgentGraphFactory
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
from src.memory import (
    DefaultMemoryManager,
    LLMMemoryCompressor,
    PgVectorLongTermMemory,
    RedisShortTermMemory,
)
from src.rag import (
    CompositeReranker,
    DefaultHybridRetriever,
    DefaultRAGPipeline,
    PostgresBM25Retriever,
    PgVectorRetriever,
)
from src.tools import DefaultToolRegistry, register_builtin_tools


@dataclass
class InfrastructureContainer:
    """Holds wired infrastructure components for dependency injection."""

    settings: Settings
    db_factory: AsyncDatabaseSessionFactory
    redis: RedisClientImpl
    task_queue: ArqTaskQueue
    llm_provider: LiteLLMProvider
    tool_registry: DefaultToolRegistry
    agent_graph_factory: DefaultAgentGraphFactory
    memory_manager: DefaultMemoryManager
    rag_pipeline: DefaultRAGPipeline
    authenticator: JWTAuthenticator
    permission_checker: DefaultPermissionChecker
    prompt_guard: DefaultPromptGuard
    tracer: OpenTelemetryTracer
    meter: PrometheusMeter
    health_checker: PlatformHealthChecker

    async def startup(self) -> None:
        """Initialize connections, extensions, and database schema."""
        async with self.db_factory.engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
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
    permission_checker = DefaultPermissionChecker()
    prompt_guard = DefaultPromptGuard()
    tool_registry = DefaultToolRegistry(permission_checker)
    register_builtin_tools(tool_registry)
    agent_graph_factory = DefaultAgentGraphFactory(
        llm_provider,
        tool_registry,
        prompt_guard=prompt_guard,
    )
    short_term = RedisShortTermMemory(redis, ttl=settings.redis_session_ttl)
    long_term = PgVectorLongTermMemory(db_factory)
    compressor = LLMMemoryCompressor(llm_provider, settings)
    memory_manager = DefaultMemoryManager(
        short_term=short_term,
        long_term=long_term,
        compressor=compressor,
        llm=llm_provider,
        settings=settings,
    )
    vector_retriever = PgVectorRetriever(db_factory)
    bm25_retriever = PostgresBM25Retriever(db_factory)
    hybrid_retriever = DefaultHybridRetriever(
        vector_retriever,
        bm25_retriever,
        llm_provider,
        settings,
    )
    rag_pipeline = DefaultRAGPipeline(
        db_factory=db_factory,
        llm=llm_provider,
        retriever=hybrid_retriever,
        reranker=CompositeReranker(),
        settings=settings,
    )

    return InfrastructureContainer(
        settings=settings,
        db_factory=db_factory,
        redis=redis,
        task_queue=task_queue,
        llm_provider=llm_provider,
        tool_registry=tool_registry,
        agent_graph_factory=agent_graph_factory,
        memory_manager=memory_manager,
        rag_pipeline=rag_pipeline,
        authenticator=authenticator,
        permission_checker=permission_checker,
        prompt_guard=prompt_guard,
        tracer=OpenTelemetryTracer(settings),
        meter=PrometheusMeter(),
        health_checker=health_checker,
    )
