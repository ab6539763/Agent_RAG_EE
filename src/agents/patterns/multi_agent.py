"""Multi-agent collaboration graph with supervisor delegation."""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from src.agents.base import BaseAgentGraph
from src.agents.graph import AgentType
from src.agents.messages import from_langchain_messages, to_langchain_message
from src.agents.nodes import build_system_message
from src.agents.runtime import GraphRuntime
from src.agents.state import AgentRunConfig, AgentState, MultiAgentState
from src.llm.models import CompletionRequest, Message, MessageRole

_SUPERVISOR_PROMPT = """You are a supervisor coordinating specialist agents.
Available agents: researcher (gathers and analyzes information), writer (produces polished output).
Respond with JSON: {"agent": "researcher"|"writer"|"done", "instruction": "task for the agent"}
When the task is complete, respond with {"agent": "done", "instruction": ""}."""

_RESEARCHER_PROMPT = """You are a research specialist. Analyze the given instruction thoroughly and provide detailed findings."""

_WRITER_PROMPT = """You are a writing specialist. Produce clear, well-structured output based on the given instruction and context."""


def _get_runtime(config: RunnableConfig) -> GraphRuntime:
    return config.get("configurable", {})["runtime"]


def _parse_supervisor_decision(content: str) -> tuple[str, str]:
    """Parse supervisor JSON decision."""
    match = re.search(r"\{[\s\S]*\}", content)
    if not match:
        return "researcher", content
    try:
        data = json.loads(match.group())
        return str(data.get("agent", "researcher")), str(data.get("instruction", ""))
    except json.JSONDecodeError:
        return "researcher", content


async def supervisor_node(state: MultiAgentState, config: RunnableConfig) -> dict[str, Any]:
    """Supervisor decides which specialist agent to invoke."""
    runtime = _get_runtime(config)
    messages = from_langchain_messages(list(state.get("messages", [])))
    response = await runtime.llm.acomplete(
        CompletionRequest(messages=messages, model=runtime.run_config.model, temperature=0.2),
    )
    agent, instruction = _parse_supervisor_decision(response.message.content)
    return {
        "messages": [to_langchain_message(response.message)],
        "supervisor_decision": response.message.content,
        "active_agent": agent,
        "metadata": {
            **state.get("metadata", {}),
            "instruction": instruction,
            "last_usage": response.usage.model_dump(),
        },
    }


def supervisor_route(state: MultiAgentState) -> str:
    """Route to specialist or end."""
    agent = state.get("active_agent", "done")
    if agent == "done":
        return "aggregate"
    if agent == "writer":
        return "writer"
    return "researcher"


async def _specialist_node(
    state: MultiAgentState,
    config: RunnableConfig,
    role_prompt: str,
    agent_name: str,
) -> dict[str, Any]:
    """Run a specialist agent with role-specific system prompt."""
    runtime = _get_runtime(config)
    instruction = state.get("metadata", {}).get("instruction", "")
    messages = [
        Message(role=MessageRole.SYSTEM, content=role_prompt),
        Message(role=MessageRole.USER, content=instruction),
    ]
    response = await runtime.llm.acomplete(
        CompletionRequest(messages=messages, model=runtime.run_config.model),
    )
    outputs = dict(state.get("agent_outputs", {}))
    outputs[agent_name] = response.message.content
    return {
        "messages": [AIMessage(content=response.message.content, name=agent_name)],
        "agent_outputs": outputs,
        "iteration": state.get("iteration", 0) + 1,
        "metadata": {**state.get("metadata", {}), "last_usage": response.usage.model_dump()},
    }


async def researcher_node(state: MultiAgentState, config: RunnableConfig) -> dict[str, Any]:
    """Research specialist node."""
    return await _specialist_node(state, config, _RESEARCHER_PROMPT, "researcher")


async def writer_node(state: MultiAgentState, config: RunnableConfig) -> dict[str, Any]:
    """Writer specialist node."""
    return await _specialist_node(state, config, _WRITER_PROMPT, "writer")


async def aggregator_node(state: MultiAgentState, config: RunnableConfig) -> dict[str, Any]:
    """Aggregate specialist outputs into final answer."""
    runtime = _get_runtime(config)
    outputs = state.get("agent_outputs", {})
    if outputs:
        combined = "\n\n".join(f"## {name}\n{content}" for name, content in outputs.items())
        final = combined
    else:
        messages = from_langchain_messages(list(state.get("messages", [])))
        last_content = messages[-1].content if messages else ""
        final = last_content

    return {
        "final_answer": final,
        "messages": [AIMessage(content=final)],
    }


def should_continue_loop(state: MultiAgentState) -> str:
    """Loop back to supervisor or finish."""
    iteration = state.get("iteration", 0)
    max_iter = state.get("max_iterations", 5)
    if iteration >= max_iter:
        return "aggregate"
    return "supervisor"


class MultiAgentGraph(BaseAgentGraph):
    """Multi-agent graph with supervisor delegation pattern."""

    @property
    def agent_type(self) -> AgentType:
        return AgentType.MULTI_AGENT

    def _build_graph(self) -> CompiledStateGraph:
        graph = StateGraph(MultiAgentState)
        graph.add_node("supervisor", supervisor_node)
        graph.add_node("researcher", researcher_node)
        graph.add_node("writer", writer_node)
        graph.add_node("aggregate", aggregator_node)
        graph.set_entry_point("supervisor")
        graph.add_conditional_edges(
            "supervisor",
            supervisor_route,
            {"researcher": "researcher", "writer": "writer", "aggregate": "aggregate"},
        )
        graph.add_conditional_edges(
            "researcher",
            should_continue_loop,
            {"supervisor": "supervisor", "aggregate": "aggregate"},
        )
        graph.add_conditional_edges(
            "writer",
            should_continue_loop,
            {"supervisor": "supervisor", "aggregate": "aggregate"},
        )
        graph.add_edge("aggregate", END)
        return graph.compile()

    def get_initial_state(
        self,
        config: AgentRunConfig,
        user_message: str,
        *,
        run_id: str | None = None,
    ) -> AgentState:
        """Build initial multi-agent state."""
        runtime = self._make_runtime(config)
        guarded = self._prompt_guard.wrap_user_input(user_message)
        return MultiAgentState(
            run_id=run_id or "",
            session_id=config.session_id,
            tenant_id=config.tenant_id,
            messages=[
                build_system_message(runtime, _SUPERVISOR_PROMPT),
                HumanMessage(content=guarded),
            ],
            iteration=0,
            max_iterations=min(config.max_iterations, 5),
            tool_results=[],
            final_answer=None,
            error=None,
            metadata={},
            active_agent="researcher",
            agent_outputs={},
            supervisor_decision=None,
        )
