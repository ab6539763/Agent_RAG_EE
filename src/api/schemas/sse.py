"""Server-Sent Events (SSE) schema definitions."""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.agents.events import AgentEvent


class SSEEvent(BaseModel):
    """SSE event wrapper for agent streaming responses.

    Serialized as::

        event: {event_type}
        data: {json_payload}
        id: {event_id}

    The ``id`` field enables client-side reconnection via Last-Event-ID.
    """

    event: str = Field(description="SSE event type name")
    data: str = Field(description="JSON-encoded event payload")
    id: str | None = Field(default=None, description="Event ID for reconnection")
    retry: int | None = Field(default=None, description="Reconnection delay in ms")

    @classmethod
    def from_agent_event(cls, agent_event: AgentEvent, *, event_id: str | None = None) -> SSEEvent:
        """Create an SSEEvent from an AgentEvent."""
        return cls(
            event=agent_event.event_type.value,
            data=agent_event.model_dump_json(),
            id=event_id,
        )
