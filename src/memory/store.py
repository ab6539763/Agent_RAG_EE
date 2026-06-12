"""Memory store interfaces for short-term and long-term memory."""

from __future__ import annotations

from abc import ABC, abstractmethod
from uuid import UUID

from src.memory.models import ConversationTurn, MemoryChunk, MemorySummary


class ShortTermMemory(ABC):
    """Short-term conversation memory backed by Redis.

    Stores recent conversation turns with TTL expiration.
    """

    @abstractmethod
    async def add_turn(self, turn: ConversationTurn) -> None:
        """Append a conversation turn to the session history."""
        ...

    @abstractmethod
    async def get_recent_turns(
        self,
        session_id: str,
        tenant_id: str,
        *,
        limit: int | None = None,
    ) -> list[ConversationTurn]:
        """Retrieve the most recent conversation turns."""
        ...

    @abstractmethod
    async def get_turn_count(self, session_id: str, tenant_id: str) -> int:
        """Return the number of turns stored for a session."""
        ...

    @abstractmethod
    async def clear(self, session_id: str, tenant_id: str) -> None:
        """Clear all short-term memory for a session."""
        ...

    @abstractmethod
    async def trim(self, session_id: str, tenant_id: str, keep: int) -> int:
        """Trim to keep only the most recent N turns. Returns removed count."""
        ...


class LongTermMemory(ABC):
    """Long-term vector memory backed by pgvector.

    Stores embedded memory chunks for semantic retrieval across sessions.
    """

    @abstractmethod
    async def store(self, chunk: MemoryChunk) -> UUID:
        """Store a memory chunk with its embedding vector."""
        ...

    @abstractmethod
    async def search(
        self,
        query_embedding: list[float],
        *,
        tenant_id: str,
        session_id: str | None = None,
        top_k: int = 5,
        min_score: float = 0.7,
    ) -> list[MemoryChunk]:
        """Semantic search for relevant memory chunks."""
        ...

    @abstractmethod
    async def store_summary(self, summary: MemorySummary) -> None:
        """Store a compressed conversation summary."""
        ...

    @abstractmethod
    async def get_summary(self, session_id: str, tenant_id: str) -> MemorySummary | None:
        """Retrieve the latest summary for a session."""
        ...

    @abstractmethod
    async def delete_session(self, session_id: str, tenant_id: str) -> int:
        """Delete all long-term memories for a session. Returns deleted count."""
        ...
