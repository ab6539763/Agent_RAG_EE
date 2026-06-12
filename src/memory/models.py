"""Memory domain models."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from src.llm.models import Message


class ConversationTurn(BaseModel):
    """A single turn (user message + assistant response) in a conversation."""

    turn_id: UUID
    session_id: str
    tenant_id: str
    user_message: Message
    assistant_message: Message | None = None
    tool_results: list[dict[str, Any]] = Field(default_factory=list)
    token_usage: dict[str, int] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class MemoryChunk(BaseModel):
    """A retrievable memory unit stored in long-term vector storage."""

    id: UUID
    session_id: str
    tenant_id: str
    content: str
    embedding: list[float] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    score: float | None = Field(default=None, description="Retrieval relevance score")
    created_at: datetime = Field(default_factory=datetime.utcnow)


class MemorySummary(BaseModel):
    """Compressed summary of older conversation turns."""

    session_id: str
    tenant_id: str
    summary: str
    covers_turns: int = Field(description="Number of turns compressed into this summary")
    created_at: datetime = Field(default_factory=datetime.utcnow)
