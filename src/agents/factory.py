"""Agent graph factory implementation."""

from __future__ import annotations

from src.agents.graph import AgentGraph, AgentGraphFactory, AgentType
from src.agents.patterns.multi_agent import MultiAgentGraph
from src.agents.patterns.planner_executor import PlannerExecutorGraph
from src.agents.patterns.react import ReActGraph
from src.core.prompt_guard import DefaultPromptGuard
from src.llm.provider import LLMProvider
from src.tools.registry import ToolRegistry


class DefaultAgentGraphFactory(AgentGraphFactory):
    """Factory that caches compiled agent graphs by type."""

    def __init__(
        self,
        llm: LLMProvider,
        tool_registry: ToolRegistry,
        *,
        prompt_guard: DefaultPromptGuard | None = None,
    ) -> None:
        self._llm = llm
        self._tool_registry = tool_registry
        self._prompt_guard = prompt_guard or DefaultPromptGuard()
        self._graphs: dict[AgentType, AgentGraph] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        """Register built-in agent graph implementations."""
        self.register_graph(AgentType.REACT, ReActGraph(self._llm, self._tool_registry, prompt_guard=self._prompt_guard))
        self.register_graph(
            AgentType.PLANNER_EXECUTOR,
            PlannerExecutorGraph(self._llm, self._tool_registry, prompt_guard=self._prompt_guard),
        )
        self.register_graph(
            AgentType.MULTI_AGENT,
            MultiAgentGraph(self._llm, self._tool_registry, prompt_guard=self._prompt_guard),
        )

    def get_graph(self, agent_type: AgentType) -> AgentGraph:
        """Return a compiled graph for the given agent type."""
        graph = self._graphs.get(agent_type)
        if graph is None:
            msg = f"No graph registered for agent type: {agent_type}"
            raise ValueError(msg)
        return graph

    def register_graph(self, agent_type: AgentType, graph: AgentGraph) -> None:
        """Register a custom graph implementation."""
        self._graphs[agent_type] = graph
