"""FastAPI dependency injection type aliases and protocols.

These annotations are used in route handlers to inject services,
repositories, and infrastructure clients. Concrete implementations
are wired in the application factory (Phase 5).
"""

from __future__ import annotations

from typing import Annotated, Protocol, runtime_checkable

from fastapi import Depends

from src.agents.graph import AgentGraphFactory
from src.core.config import Settings, get_settings
from src.core.security import AuthenticatedUser, Authenticator
from src.infrastructure.database import DatabaseSessionFactory
from src.infrastructure.queue import TaskQueue
from src.infrastructure.redis_client import RedisClient
from src.llm.provider import LLMProvider
from src.memory.manager import MemoryManager
from src.rag.pipeline import RAGPipeline
from src.tools.registry import ToolRegistry


# --- Type aliases for FastAPI Depends ---

SettingsDep = Annotated[Settings, Depends(get_settings)]


@runtime_checkable
class CurrentUserProvider(Protocol):
    """Protocol for extracting the authenticated user from a request."""

    async def __call__(self) -> AuthenticatedUser:
        """Return the authenticated user for the current request."""
        ...


# --- Service container protocol ---

@runtime_checkable
class ServiceContainer(Protocol):
    """Container holding all injectable service instances.

    Created once at application startup and stored in app.state.
    """

    @property
    def settings(self) -> Settings: ...

    @property
    def db_factory(self) -> DatabaseSessionFactory: ...

    @property
    def redis(self) -> RedisClient: ...

    @property
    def llm_provider(self) -> LLMProvider: ...

    @property
    def tool_registry(self) -> ToolRegistry: ...

    @property
    def memory_manager(self) -> MemoryManager: ...

    @property
    def rag_pipeline(self) -> RAGPipeline: ...

    @property
    def agent_graph_factory(self) -> AgentGraphFactory: ...

    @property
    def task_queue(self) -> TaskQueue: ...

    @property
    def authenticator(self) -> Authenticator: ...
