"""Application container combining infrastructure and services."""

from __future__ import annotations

from dataclasses import dataclass

from src.core.auth import DefaultPermissionChecker
from src.core.config import Settings
from src.core.health import PlatformHealthChecker
from src.core.metrics import PrometheusMeter
from src.core.prompt_guard import DefaultPromptGuard
from src.core.security import Authenticator
from src.core.tracing import OpenTelemetryTracer
from src.infrastructure.bootstrap import InfrastructureContainer, create_infrastructure
from src.infrastructure.database import DatabaseSessionFactory
from src.infrastructure.queue import TaskQueue
from src.infrastructure.redis_client import RedisClient
from src.llm.provider import LLMProvider
from src.memory.manager import MemoryManager
from src.rag.pipeline import RAGPipeline
from src.service.agent_service import AgentService
from src.service.container import ServiceContainer, create_services
from src.service.rag_service import RAGService
from src.service.task_service import TaskService
from src.platform.service import PlatformConsoleService
from src.tools.registry import ToolRegistry


@dataclass
class AppContainer:
    """Full application container for FastAPI dependency injection."""

    infra: InfrastructureContainer
    services: ServiceContainer
    platform_service: PlatformConsoleService

    @property
    def settings(self) -> Settings:
        return self.infra.settings

    @property
    def db_factory(self) -> DatabaseSessionFactory:
        return self.infra.db_factory

    @property
    def redis(self) -> RedisClient:
        return self.infra.redis

    @property
    def llm_provider(self) -> LLMProvider:
        return self.infra.llm_provider

    @property
    def tool_registry(self) -> ToolRegistry:
        return self.infra.tool_registry

    @property
    def memory_manager(self) -> MemoryManager:
        return self.infra.memory_manager

    @property
    def rag_pipeline(self) -> RAGPipeline:
        return self.infra.rag_pipeline

    @property
    def agent_graph_factory(self) -> AgentGraphFactory:
        return self.infra.agent_graph_factory

    @property
    def task_queue(self) -> TaskQueue:
        return self.infra.task_queue

    @property
    def authenticator(self) -> Authenticator:
        return self.infra.authenticator

    @property
    def permission_checker(self) -> DefaultPermissionChecker:
        return self.infra.permission_checker

    @property
    def prompt_guard(self) -> DefaultPromptGuard:
        return self.infra.prompt_guard

    @property
    def health_checker(self) -> PlatformHealthChecker:
        return self.infra.health_checker

    @property
    def meter(self) -> PrometheusMeter:
        return self.infra.meter

    @property
    def tracer(self) -> OpenTelemetryTracer:
        return self.infra.tracer

    @property
    def agent_service(self) -> AgentService:
        return self.services.agent_service

    @property
    def rag_service(self) -> RAGService:
        return self.services.rag_service

    @property
    def task_service(self) -> TaskService:
        return self.services.task_service

    async def startup(self) -> None:
        await self.infra.startup()

    async def shutdown(self) -> None:
        await self.infra.shutdown()


async def create_app_container(settings: Settings | None = None) -> AppContainer:
    """Create and wire the full application container."""
    from src.core.config import get_settings

    resolved = settings or get_settings()
    infra = await create_infrastructure(resolved)
    services = create_services(infra)
    platform_service = PlatformConsoleService(
        settings=resolved,
        health_checker=infra.health_checker,
    )
    return AppContainer(infra=infra, services=services, platform_service=platform_service)
