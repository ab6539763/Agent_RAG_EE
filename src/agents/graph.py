"""Agent graph interface and type definitions."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from enum import StrEnum
from uuid import UUID

from src.agents.events import AgentEvent
from src.agents.state import AgentRunConfig, AgentRunResult, AgentState


class AgentType(StrEnum):
    """Supported agent orchestration patterns."""

    REACT = "react"
    PLANNER_EXECUTOR = "planner_executor"
    MULTI_AGENT = "multi_agent"


class AgentGraph(ABC):
    """Abstract interface for a compiled LangGraph agent graph.

    Each agent type (ReAct, Planner-Executor, Multi-Agent) implements
    this interface. The graph is compiled once and reused across runs.
    """

    @property
    @abstractmethod
    def agent_type(self) -> AgentType:
        """Return the agent orchestration pattern type."""
        ...

    @abstractmethod
    async def arun(
        self,
        config: AgentRunConfig,
        user_message: str,
    ) -> AgentRunResult:
        """Execute the agent graph to completion (non-streaming).

        Args:
            config: Run configuration including session, tools, model.
            user_message: The user's input message.

        Returns:
            Complete run result with answer and metadata.
        """
        ...

    @abstractmethod
    async def astream(
        self,
        config: AgentRunConfig,
        user_message: str,
    ) -> AsyncIterator[AgentEvent]:
        """Execute the agent graph with streaming events.

        Yields:
            AgentEvent objects for each step, tool call, token, etc.
        """
        ...

    @abstractmethod
    async def resume(
        self,
        run_id: UUID,
        *,
        approval: bool | None = None,
        checkpoint: dict[str, object] | None = None,
    ) -> AsyncIterator[AgentEvent]:
        """Resume a paused or approval-waiting agent run.

        Args:
            run_id: The run to resume.
            approval: Human approval decision (for HITL gates).
            checkpoint: Optional checkpoint override.

        Yields:
            AgentEvent objects from the resumed execution.
        """
        ...

    @abstractmethod
    def get_initial_state(
        self,
        config: AgentRunConfig,
        user_message: str,
        *,
        run_id: str | None = None,
    ) -> AgentState:
        """Build the initial graph state from run configuration."""
        ...


class AgentGraphFactory(ABC):
    """Factory for creating and caching compiled agent graphs."""

    @abstractmethod
    def get_graph(self, agent_type: AgentType) -> AgentGraph:
        """Return a compiled graph for the given agent type.

        Graphs are compiled once and cached as singletons.
        """
        ...

    @abstractmethod
    def register_graph(self, agent_type: AgentType, graph: AgentGraph) -> None:
        """Register a custom graph implementation for an agent type."""
        ...
