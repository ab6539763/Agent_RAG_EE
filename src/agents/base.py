"""Base agent graph with shared run/stream logic."""

from __future__ import annotations

import time
from abc import ABC
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

from langchain_core.messages import HumanMessage
from langgraph.graph.state import CompiledStateGraph

from src.agents.events import AgentEvent
from src.agents.graph import AgentGraph, AgentType
from src.agents.messages import from_langchain_messages, to_langchain_message
from src.agents.runtime import GraphRuntime
from src.agents.state import AgentRunConfig, AgentRunResult, AgentState, ToolExecutionResult
from src.core.prompt_guard import DefaultPromptGuard
from src.llm.models import Message, MessageRole, TokenUsage
from src.llm.provider import LLMProvider
from src.tools.registry import ToolRegistry


class BaseAgentGraph(AgentGraph, ABC):
    """Shared execution logic for compiled LangGraph agents."""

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
        self._compiled: CompiledStateGraph = self._build_graph()
        self._checkpoints: dict[str, dict[str, Any]] = {}

    def _build_graph(self) -> CompiledStateGraph:
        """Subclasses implement graph construction."""
        raise NotImplementedError

    def _make_runtime(
        self,
        config: AgentRunConfig,
        *,
        user_permissions: list[str] | None = None,
    ) -> GraphRuntime:
        return GraphRuntime(
            llm=self._llm,
            tool_registry=self._tool_registry,
            permission_checker=__import__(
                "src.core.auth", fromlist=["DefaultPermissionChecker"]
            ).DefaultPermissionChecker(),
            prompt_guard=self._prompt_guard,
            run_config=config,
            user_permissions=user_permissions or ["tools:use", "agent:run"],
        )

    def _graph_config(self, runtime: GraphRuntime) -> dict[str, Any]:
        return {"configurable": {"runtime": runtime}}

    async def arun(
        self,
        config: AgentRunConfig,
        user_message: str,
    ) -> AgentRunResult:
        """Execute the agent graph to completion."""
        run_id = uuid4()
        start = time.perf_counter()
        runtime = self._make_runtime(config)
        initial = self.get_initial_state(config, user_message, run_id=str(run_id))
        final_state = await self._compiled.ainvoke(initial, config=self._graph_config(runtime))
        duration_ms = (time.perf_counter() - start) * 1000
        return self._build_result(run_id, config, final_state, duration_ms)

    async def astream(
        self,
        config: AgentRunConfig,
        user_message: str,
    ) -> AsyncIterator[AgentEvent]:
        """Execute with streaming AgentEvent output."""
        run_id = uuid4()
        start = time.perf_counter()
        runtime = self._make_runtime(config)
        initial = self.get_initial_state(config, user_message, run_id=str(run_id))

        yield AgentEvent.run_started(run_id, self.agent_type.value)

        final_state: dict[str, Any] = initial
        async for chunk in self._compiled.astream(initial, config=self._graph_config(runtime)):
            for node_name, state_update in chunk.items():
                final_state = {**final_state, **state_update}
                yield AgentEvent.step(run_id, node_name, str(state_update)[:200])
                if "messages" in state_update:
                    for msg in state_update["messages"]:
                        if hasattr(msg, "content") and msg.content and not getattr(msg, "tool_calls", None):
                            yield AgentEvent.token(run_id, str(msg.content))
                if "tool_results" in state_update:
                    for tr in state_update["tool_results"]:
                        if isinstance(tr, ToolExecutionResult):
                            yield AgentEvent.tool_result(run_id, tr)
                        elif isinstance(tr, dict):
                            yield AgentEvent.tool_result(run_id, ToolExecutionResult(**tr))

        usage_data = final_state.get("metadata", {}).get("last_usage", {})
        total_usage = TokenUsage(**usage_data) if usage_data else TokenUsage()
        duration_ms = (time.perf_counter() - start) * 1000
        yield AgentEvent.run_completed(run_id, total_usage, duration_ms)

    async def resume(
        self,
        run_id: UUID,
        *,
        approval: bool | None = None,
        checkpoint: dict[str, object] | None = None,
    ) -> AsyncIterator[AgentEvent]:
        """Resume from an in-memory checkpoint."""
        key = str(run_id)
        stored = checkpoint or self._checkpoints.get(key)
        if stored is None:
            yield AgentEvent.error(key, "CHECKPOINT_NOT_FOUND", f"No checkpoint for run {run_id}")
            return
        if approval is False:
            yield AgentEvent.error(key, "APPROVAL_REJECTED", "Human approval was rejected")
            return

        yield AgentEvent.run_started(run_id, self.agent_type.value)
        runtime: GraphRuntime = stored["runtime"]
        state: dict[str, Any] = stored["state"]
        final_state = await self._compiled.ainvoke(state, config=self._graph_config(runtime))
        result = self._build_result(
            run_id,
            runtime.run_config,
            final_state,
            0.0,
        )
        yield AgentEvent.token(run_id, result.answer)
        yield AgentEvent.run_completed(run_id, TokenUsage(), 0.0)

    def save_checkpoint(self, run_id: UUID, state: dict[str, Any], runtime: GraphRuntime) -> None:
        """Store checkpoint for human-in-the-loop resume."""
        self._checkpoints[str(run_id)] = {"state": state, "runtime": runtime}

    def _build_result(
        self,
        run_id: UUID,
        config: AgentRunConfig,
        state: dict[str, Any],
        duration_ms: float,
    ) -> AgentRunResult:
        messages = from_langchain_messages(list(state.get("messages", [])))
        answer = state.get("final_answer") or _extract_final_answer(messages)
        usage_data = state.get("metadata", {}).get("last_usage", {})
        return AgentRunResult(
            run_id=run_id,
            session_id=config.session_id,
            answer=answer,
            messages=messages,
            tool_results=list(state.get("tool_results", [])),
            iterations=state.get("iteration", 0),
            token_usage=usage_data,
            duration_ms=duration_ms,
        )

    def get_initial_state(
        self,
        config: AgentRunConfig,
        user_message: str,
        *,
        run_id: str | None = None,
    ) -> AgentState:
        """Build initial graph state. Subclasses implement pattern-specific state."""
        raise NotImplementedError


def _extract_final_answer(messages: list[Message]) -> str:
    """Extract the last assistant message as the final answer."""
    for msg in reversed(messages):
        if msg.role == MessageRole.ASSISTANT and msg.content:
            return msg.content
    return ""
