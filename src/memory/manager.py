"""Memory manager orchestrating short-term, long-term, and compression."""

from __future__ import annotations

from abc import ABC, abstractmethod

from pydantic import BaseModel, Field

from src.llm.models import Message
from src.memory.models import ConversationTurn, MemoryChunk


class ConversationContext(BaseModel):
    """Assembled conversation context for agent execution."""

    session_id: str
    tenant_id: str
    summary: str | None = None
    recent_turns: list[ConversationTurn] = Field(default_factory=list)
    retrieved_memories: list[MemoryChunk] = Field(default_factory=list)
    messages: list[Message] = Field(
        default_factory=list,
        description="Fully assembled message list ready for LLM",
    )


class MemoryManager(ABC):
    """High-level memory orchestrator combining all memory subsystems."""

    @abstractmethod
    async def load_context(
        self,
        session_id: str,
        tenant_id: str,
        *,
        query: str | None = None,
    ) -> ConversationContext:
        """Load and assemble conversation context for an agent run.

        Assembly order: system prompt → summary → recent turns → retrieved memories.

        Args:
            session_id: Conversation session identifier.
            tenant_id: Tenant for isolation.
            query: Optional query for long-term memory retrieval.
        """
        ...

    @abstractmethod
    async def save_turn(self, turn: ConversationTurn) -> None:
        """Save a conversation turn to short-term and async long-term storage.

        Also triggers compression if the turn count exceeds threshold.
        """
        ...

    @abstractmethod
    async def search_relevant(
        self,
        query: str,
        tenant_id: str,
        *,
        session_id: str | None = None,
        top_k: int = 5,
    ) -> list[MemoryChunk]:
        """Search long-term memory for relevant chunks."""
        ...

    @abstractmethod
    async def clear_session(self, session_id: str, tenant_id: str) -> None:
        """Clear all memory (short-term + long-term) for a session."""
        ...
