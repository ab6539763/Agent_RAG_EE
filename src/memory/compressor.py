"""Memory compression interface for context window management."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.memory.models import ConversationTurn, MemorySummary


class MemoryCompressor(ABC):
    """Abstract memory compressor that summarizes old conversation turns.

    Triggered when short-term memory exceeds the configured threshold.
    Uses the LLM to generate a concise summary of older turns.
    """

    @abstractmethod
    async def compress(
        self,
        turns: list[ConversationTurn],
        existing_summary: MemorySummary | None = None,
    ) -> MemorySummary:
        """Compress a list of conversation turns into a summary.

        Args:
            turns: Older turns to compress (typically all but the most recent N).
            existing_summary: Previous summary to incorporate (incremental compression).

        Returns:
            A new MemorySummary covering the compressed turns.
        """
        ...

    @abstractmethod
    def should_compress(self, turn_count: int) -> bool:
        """Return True if compression should be triggered."""
        ...
