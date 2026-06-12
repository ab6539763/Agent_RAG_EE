"""Agent execution events for SSE streaming."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from src.agents.state import ToolExecutionResult
from src.llm.models import TokenUsage, ToolCall


class AgentEventType(StrEnum):
    """Types of events emitted during agent execution."""

    RUN_STARTED = "run_started"
    STEP = "step"
    THOUGHT = "thought"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    TOKEN = "token"
    PLAN = "plan"
    DELEGATION = "delegation"
    APPROVAL_REQUIRED = "approval_required"
    ERROR = "error"
    RUN_COMPLETED = "run_completed"


class AgentEvent(BaseModel):
    """A single event in the agent execution stream.

    Serialized to SSE format::
        event: {event_type}
        data: {json}
    """

    event_type: AgentEventType
    run_id: UUID
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def run_started(cls, run_id: UUID, agent_type: str) -> AgentEvent:
        """Create a run_started event."""
        return cls(
            event_type=AgentEventType.RUN_STARTED,
            run_id=run_id,
            data={"agent_type": agent_type},
        )

    @classmethod
    def step(cls, run_id: UUID, node: str, content: str) -> AgentEvent:
        """Create a step event for a graph node execution."""
        return cls(
            event_type=AgentEventType.STEP,
            run_id=run_id,
            data={"node": node, "content": content},
        )

    @classmethod
    def thought(cls, run_id: UUID, content: str) -> AgentEvent:
        """Create a thought event for ReAct reasoning."""
        return cls(
            event_type=AgentEventType.THOUGHT,
            run_id=run_id,
            data={"content": content},
        )

    @classmethod
    def tool_call(cls, run_id: UUID, tool_call: ToolCall) -> AgentEvent:
        """Create a tool_call event."""
        return cls(
            event_type=AgentEventType.TOOL_CALL,
            run_id=run_id,
            data={
                "id": tool_call.id,
                "name": tool_call.name,
                "arguments": tool_call.arguments,
            },
        )

    @classmethod
    def tool_result(cls, run_id: UUID, result: ToolExecutionResult) -> AgentEvent:
        """Create a tool_result event."""
        return cls(
            event_type=AgentEventType.TOOL_RESULT,
            run_id=run_id,
            data=result.model_dump(),
        )

    @classmethod
    def token(cls, run_id: UUID, content: str) -> AgentEvent:
        """Create a token event for streaming output."""
        return cls(
            event_type=AgentEventType.TOKEN,
            run_id=run_id,
            data={"content": content},
        )

    @classmethod
    def plan(cls, run_id: UUID, steps: list[dict[str, Any]]) -> AgentEvent:
        """Create a plan event for Planner-Executor mode."""
        return cls(
            event_type=AgentEventType.PLAN,
            run_id=run_id,
            data={"steps": steps},
        )

    @classmethod
    def approval_required(cls, run_id: UUID, action: str, context: dict[str, Any]) -> AgentEvent:
        """Create an approval_required event for human-in-the-loop."""
        return cls(
            event_type=AgentEventType.APPROVAL_REQUIRED,
            run_id=run_id,
            data={"action": action, "context": context},
        )

    @classmethod
    def error(cls, run_id: UUID, code: str, message: str) -> AgentEvent:
        """Create an error event."""
        return cls(
            event_type=AgentEventType.ERROR,
            run_id=run_id,
            data={"code": code, "message": message},
        )

    @classmethod
    def run_completed(cls, run_id: UUID, usage: TokenUsage, duration_ms: float) -> AgentEvent:
        """Create a run_completed event."""
        return cls(
            event_type=AgentEventType.RUN_COMPLETED,
            run_id=run_id,
            data={
                "usage": usage.model_dump(),
                "duration_ms": duration_ms,
            },
        )

    def to_sse(self) -> dict[str, str]:
        """Convert to SSE-compatible dict with event and data fields."""
        return {
            "event": self.event_type.value,
            "data": self.model_dump_json(),
        }
