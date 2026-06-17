"""Service layer wiring from infrastructure container."""

from __future__ import annotations

from dataclasses import dataclass

from src.infrastructure.bootstrap import InfrastructureContainer
from src.service.agent_service import AgentService
from src.service.agent_service_impl import DefaultAgentService
from src.service.rag_service import RAGService
from src.service.rag_service_impl import DefaultRAGService
from src.service.task_service import TaskService
from src.service.task_service_impl import DefaultTaskService


@dataclass
class ServiceContainer:
    """Holds wired service instances for API dependency injection."""

    agent_service: AgentService
    rag_service: RAGService
    task_service: TaskService

    def register_task_handlers(self) -> None:
        """Register ARQ task handlers."""
        if isinstance(self.task_service, DefaultTaskService):
            self.task_service.register_handlers()


def create_services(infra: InfrastructureContainer) -> ServiceContainer:
    """Wire service implementations from infrastructure dependencies."""
    agent_service = DefaultAgentService(
        settings=infra.settings,
        graph_factory=infra.agent_graph_factory,
        memory_manager=infra.memory_manager,
        prompt_guard=infra.prompt_guard,
        meter=infra.meter,
    )
    rag_service = DefaultRAGService(pipeline=infra.rag_pipeline)
    task_service = DefaultTaskService(
        task_queue=infra.task_queue,
        agent_service=agent_service,
    )
    container = ServiceContainer(
        agent_service=agent_service,
        rag_service=rag_service,
        task_service=task_service,
    )
    container.register_task_handlers()
    return container
