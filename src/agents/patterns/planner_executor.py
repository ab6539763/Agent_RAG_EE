"""Planner-Executor agent graph implementation."""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from src.agents.base import BaseAgentGraph, _extract_final_answer
from src.agents.graph import AgentType
from src.agents.messages import from_langchain_messages, to_langchain_message
from src.agents.nodes import build_system_message
from src.agents.runtime import GraphRuntime
from src.agents.state import AgentRunConfig, AgentState, PlanStep, PlannerExecutorState, ToolExecutionResult
from src.core.security import AuthenticatedUser
from src.llm.models import CompletionRequest, MessageRole
from src.tools.base import ToolContext

_PLANNER_PROMPT = """You are a planning agent. Break down the user's task into clear, sequential steps.
Respond with a JSON array of steps, each with: step_id (int), description (str), tool_name (str or null), tool_args (object or null).
Example: [{"step_id": 1, "description": "Calculate 2+2", "tool_name": "calculator", "tool_args": {"expression": "2+2"}}]"""

_SYNTHESIZER_PROMPT = """You are a synthesis agent. Given the original task and executed step results,
provide a clear, comprehensive final answer."""


def _get_runtime(config: RunnableConfig) -> GraphRuntime:
    return config.get("configurable", {})["runtime"]


async def planner_node(state: PlannerExecutorState, config: RunnableConfig) -> dict[str, Any]:
    """Generate an execution plan using the LLM."""
    runtime = _get_runtime(config)
    messages = from_langchain_messages(list(state.get("messages", [])))
    response = await runtime.llm.acomplete(
        CompletionRequest(
            messages=messages,
            model=runtime.run_config.model,
            temperature=0.3,
        ),
    )
    plan_raw = response.message.content
    plan = _parse_plan(plan_raw)
    return {
        "messages": [to_langchain_message(response.message)],
        "plan": plan,
        "plan_raw": plan_raw,
        "current_step_index": 0,
        "metadata": {"last_usage": response.usage.model_dump()},
    }


def _parse_plan(plan_raw: str) -> list[PlanStep]:
    """Parse JSON plan from LLM output."""
    match = re.search(r"\[[\s\S]*\]", plan_raw)
    if not match:
        return [PlanStep(step_id=1, description=plan_raw, status="pending")]
    try:
        data = json.loads(match.group())
        return [
            PlanStep(
                step_id=item.get("step_id", i + 1),
                description=item.get("description", ""),
                tool_name=item.get("tool_name"),
                tool_args=item.get("tool_args"),
                status="pending",
            )
            for i, item in enumerate(data)
        ]
    except json.JSONDecodeError:
        return [PlanStep(step_id=1, description=plan_raw, status="pending")]


async def executor_node(state: PlannerExecutorState, config: RunnableConfig) -> dict[str, Any]:
    """Execute the current plan step."""
    runtime = _get_runtime(config)
    plan = list(state.get("plan", []))
    index = state.get("current_step_index", 0)
    if index >= len(plan):
        return {}

    step = plan[index]
    step.status = "running"
    tool_results = list(state.get("tool_results", []))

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

    if step.tool_name:
        result = await runtime.tool_registry.execute(
            step.tool_name,
            step.tool_args or {},
            ctx,
        )
        output = result.output if result.success else (result.error or "failed")
        step.result = output
        step.status = "completed"
        tool_results.append(
            ToolExecutionResult(
                tool_call_id=f"plan_{step.step_id}",
                tool_name=step.tool_name,
                arguments=step.tool_args or {},
                result=output,
                success=result.success,
                error=result.error,
            ),
        )
    else:
        step.result = step.description
        step.status = "completed"

    plan[index] = step
    return {
        "plan": plan,
        "current_step_index": index + 1,
        "tool_results": tool_results,
        "iteration": state.get("iteration", 0) + 1,
    }


def executor_should_continue(state: PlannerExecutorState) -> str:
    """Continue executing plan steps or move to synthesis."""
    plan = state.get("plan", [])
    index = state.get("current_step_index", 0)
    if index < len(plan):
        return "execute"
    return "synthesize"


async def synthesizer_node(state: PlannerExecutorState, config: RunnableConfig) -> dict[str, Any]:
    """Synthesize final answer from plan execution results."""
    runtime = _get_runtime(config)
    plan = state.get("plan", [])
    summary = "\n".join(
        f"Step {s.step_id}: {s.description} -> {s.result or 'N/A'}" for s in plan
    )
    messages = from_langchain_messages(list(state.get("messages", [])))
    messages.append(
        __import__("src.llm.models", fromlist=["Message"]).Message(
            role=MessageRole.USER,
            content=f"Step results:\n{summary}\n\nProvide the final answer.",
        ),
    )
    synth_messages = [
        __import__("src.llm.models", fromlist=["Message"]).Message(
            role=MessageRole.SYSTEM,
            content=_SYNTHESIZER_PROMPT,
        ),
        *messages,
    ]
    response = await runtime.llm.acomplete(
        CompletionRequest(messages=synth_messages, model=runtime.run_config.model),
    )
    return {
        "messages": [to_langchain_message(response.message)],
        "final_answer": response.message.content,
        "metadata": {"last_usage": response.usage.model_dump()},
    }


class PlannerExecutorGraph(BaseAgentGraph):
    """Planner-Executor agent that decomposes tasks then executes steps."""

    @property
    def agent_type(self) -> AgentType:
        return AgentType.PLANNER_EXECUTOR

    def _build_graph(self) -> CompiledStateGraph:
        graph = StateGraph(PlannerExecutorState)
        graph.add_node("planner", planner_node)
        graph.add_node("executor", executor_node)
        graph.add_node("synthesizer", synthesizer_node)
        graph.set_entry_point("planner")
        graph.add_edge("planner", "executor")
        graph.add_conditional_edges(
            "executor",
            executor_should_continue,
            {"execute": "executor", "synthesize": "synthesizer"},
        )
        graph.add_edge("synthesizer", END)
        return graph.compile()

    def get_initial_state(
        self,
        config: AgentRunConfig,
        user_message: str,
        *,
        run_id: str | None = None,
    ) -> AgentState:
        """Build initial planner-executor state."""
        runtime = self._make_runtime(config)
        guarded = self._prompt_guard.wrap_user_input(user_message)
        planner_system = build_system_message(runtime, _PLANNER_PROMPT)
        return PlannerExecutorState(
            run_id=run_id or "",
            session_id=config.session_id,
            tenant_id=config.tenant_id,
            messages=[planner_system, HumanMessage(content=guarded)],
            iteration=0,
            max_iterations=config.max_iterations,
            tool_results=[],
            final_answer=None,
            error=None,
            metadata={},
            plan=[],
            current_step_index=0,
            plan_raw=None,
        )
