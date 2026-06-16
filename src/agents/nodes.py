"""Shared LangGraph node functions for agent patterns."""

from __future__ import annotations

import json
import time
from typing import Any

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig

from src.agents.messages import to_langchain_message
from src.agents.runtime import GraphRuntime
from src.agents.state import ReActState, ToolExecutionResult
from src.core.exceptions import AgentMaxIterationsError
from src.core.security import AuthenticatedUser
from src.llm.models import CompletionRequest, ToolCall
from src.tools.base import ToolContext


def _get_runtime(config: RunnableConfig) -> GraphRuntime:
    configurable = config.get("configurable", {})
    return configurable["runtime"]


async def react_agent_node(state: ReActState, config: RunnableConfig) -> dict[str, Any]:
    """Call the LLM with tools (ReAct think step)."""
    runtime = _get_runtime(config)
    iteration = state.get("iteration", 0) + 1
    max_iterations = state.get("max_iterations", runtime.run_config.max_iterations)

    if iteration > max_iterations:
        raise AgentMaxIterationsError(
            f"Agent exceeded maximum iterations ({max_iterations})",
        )

    tool_defs = runtime.tool_registry.get_tool_definitions(
        tool_names=runtime.run_config.tools,
        permissions=runtime.user_permissions,
    )

    from src.agents.messages import from_langchain_messages

    domain_messages = from_langchain_messages(list(state.get("messages", [])))
    response = await runtime.llm.acomplete(
        CompletionRequest(
            messages=domain_messages,
            model=runtime.run_config.model,
            tools=tool_defs or None,
            tool_choice="auto" if tool_defs else "none",
        ),
    )

    return {
        "messages": [to_langchain_message(response.message)],
        "iteration": iteration,
        "metadata": {
            **state.get("metadata", {}),
            "last_usage": response.usage.model_dump(),
        },
    }


async def react_tools_node(state: ReActState, config: RunnableConfig) -> dict[str, Any]:
    """Execute tool calls from the last assistant message."""
    runtime = _get_runtime(config)
    messages = list(state.get("messages", []))
    if not messages:
        return {}

    last = messages[-1]
    if not isinstance(last, AIMessage) or not last.tool_calls:
        return {}

    tool_messages: list[ToolMessage] = []
    tool_results: list[ToolExecutionResult] = list(state.get("tool_results", []))

    user = AuthenticatedUser(
        user_id=runtime.user_id,
        tenant_id=runtime.tenant_id,
        permissions=runtime.user_permissions,
        auth_method="internal",
    )
    ctx = ToolContext(
        tenant_id=runtime.tenant_id,
        user=user,
        session_id=runtime.session_id,
        run_id=state.get("run_id", ""),
    )

    for tc in last.tool_calls:
        tool_call = ToolCall(
            id=tc.get("id", ""),
            name=tc.get("name", ""),
            arguments=tc.get("args", {}) if isinstance(tc.get("args"), dict) else json.loads(tc.get("args", "{}")),
        )
        start = time.perf_counter()
        result = await runtime.tool_registry.execute(
            tool_call.name,
            tool_call.arguments,
            ctx,
        )
        duration_ms = (time.perf_counter() - start) * 1000
        wrapped = runtime.prompt_guard.wrap_tool_output(tool_call.name, result.output or result.error or "")
        tool_results.append(
            ToolExecutionResult(
                tool_call_id=tool_call.id,
                tool_name=tool_call.name,
                arguments=tool_call.arguments,
                result=wrapped,
                success=result.success,
                error=result.error,
                duration_ms=duration_ms,
            ),
        )
        tool_messages.append(
            ToolMessage(
                content=wrapped,
                tool_call_id=tool_call.id,
                name=tool_call.name,
            ),
        )

    return {
        "messages": tool_messages,
        "tool_results": tool_results,
    }


def react_should_continue(state: ReActState) -> str:
    """Route to tools node or end based on last message."""
    messages = state.get("messages", [])
    if not messages:
        return "end"
    last = messages[-1]
    if isinstance(last, AIMessage) and last.tool_calls:
        return "tools"
    return "end"


def build_system_message(runtime: GraphRuntime, default_prompt: str) -> SystemMessage:
    """Build the system message for an agent run."""
    prompt = runtime.run_config.system_prompt or default_prompt
    return SystemMessage(content=prompt)
