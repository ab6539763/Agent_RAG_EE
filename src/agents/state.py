"""Agent state definitions for LangGraph graphs."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict
from uuid import UUID

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

from src.llm.models import Message, ToolCall


class ToolExecutionResult(BaseModel):
    """Result of a single tool execution within an agent run."""

    tool_call_id: str
    tool_name: str
    arguments: dict[str, Any]
    result: str
    success: bool = True
    error: str | None = None
    duration_ms: float | None = None


class PlanStep(BaseModel):
    """A single step in a planner-generated execution plan."""

    step_id: int
    description: str
    tool_name: str | None = None
    tool_args: dict[str, Any] | None = None
    status: str = "pending"
    result: str | None = None


class AgentState(TypedDict, total=False):
    """Base state schema shared by all LangGraph agent graphs.

    Uses LangGraph's ``add_messages`` reducer to append messages
  instead of replacing the list.
    """

    run_id: str
    session_id: str
    tenant_id: str
    messages: Annotated[list[AnyMessage], add_messages]
    iteration: int
    max_iterations: int
    tool_results: list[ToolExecutionResult]
    final_answer: str | None
    error: str | None
    metadata: dict[str, Any]


class ReActState(AgentState, total=False):
    """State for ReAct (Reason + Act) agent graph."""

    current_thought: str | None


class PlannerExecutorState(AgentState, total=False):
    """State for Planner-Executor agent graph."""

    plan: list[PlanStep]
    current_step_index: int
    plan_raw: str | None


class MultiAgentState(AgentState, total=False):
    """State for multi-agent collaboration graph."""

    active_agent: str
    agent_outputs: dict[str, str]
    supervisor_decision: str | None


class AgentRunConfig(BaseModel):
    """Configuration for a single agent run."""

    agent_type: str
    session_id: str
    tenant_id: str
    user_id: str
    model: str | None = None
    max_iterations: int = 15
    tools: list[str] | None = Field(
        default=None,
        description="Tool names to enable; None means all permitted",
    )
    system_prompt: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentRunResult(BaseModel):
    """Final result of an agent run."""

    run_id: UUID
    session_id: str
    answer: str
    messages: list[Message]
    tool_results: list[ToolExecutionResult]
    iterations: int
    token_usage: dict[str, int] = Field(default_factory=dict)
    duration_ms: float = 0.0
