"""ReAct agent graph implementation."""

from __future__ import annotations

from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from langchain_core.messages import HumanMessage

from src.agents.base import BaseAgentGraph
from src.agents.graph import AgentType
from src.agents.nodes import (
    build_system_message,
    react_agent_node,
    react_should_continue,
    react_tools_node,
)
from src.agents.runtime import GraphRuntime
from src.agents.state import AgentRunConfig, AgentState, ReActState
from src.core.prompt_guard import DefaultPromptGuard
from src.llm.provider import LLMProvider
from src.tools.registry import ToolRegistry

_REACT_SYSTEM_PROMPT = """You are a helpful AI assistant with access to tools.
Use tools when needed to answer the user's question accurately.
Think step by step, call tools when necessary, and provide a clear final answer."""


class ReActGraph(BaseAgentGraph):
    """ReAct (Reason + Act) agent using a think-act-observe loop."""

    @property
    def agent_type(self) -> AgentType:
        return AgentType.REACT

    def _build_graph(self) -> CompiledStateGraph:
        graph = StateGraph(ReActState)
        graph.add_node("agent", react_agent_node)
        graph.add_node("tools", react_tools_node)
        graph.set_entry_point("agent")
        graph.add_conditional_edges(
            "agent",
            react_should_continue,
            {"tools": "tools", "end": END},
        )
        graph.add_edge("tools", "agent")
        return graph.compile()

    def get_initial_state(
        self,
        config: AgentRunConfig,
        user_message: str,
        *,
        run_id: str | None = None,
    ) -> AgentState:
        """Build initial ReAct state with system prompt and user message."""
        runtime = self._make_runtime(config)
        guarded = self._prompt_guard.wrap_user_input(user_message)
        return ReActState(
            run_id=run_id or "",
            session_id=config.session_id,
            tenant_id=config.tenant_id,
            messages=[
                build_system_message(runtime, _REACT_SYSTEM_PROMPT),
                HumanMessage(content=guarded),
            ],
            iteration=0,
            max_iterations=config.max_iterations,
            tool_results=[],
            final_answer=None,
            error=None,
            metadata={},
            current_thought=None,
        )
