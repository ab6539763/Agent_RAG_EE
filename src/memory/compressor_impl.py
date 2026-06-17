"""LLM-based memory compression implementation."""

from __future__ import annotations

from src.core.config import Settings
from src.llm.models import CompletionRequest, Message, MessageRole
from src.llm.provider import LLMProvider
from src.memory.compressor import MemoryCompressor
from src.memory.models import ConversationTurn, MemorySummary

_SUMMARY_PROMPT = """You are a conversation summarizer. Produce a concise summary that preserves
key facts, decisions, and user preferences. If an existing summary is provided, merge it with new turns."""


class LLMMemoryCompressor(MemoryCompressor):
    """Compress conversation turns into a summary using the LLM."""

    def __init__(self, llm: LLMProvider, settings: Settings) -> None:
        self._llm = llm
        self._threshold = settings.agent_compress_threshold

    def should_compress(self, turn_count: int) -> bool:
        """Return True when turn count exceeds the configured threshold."""
        return turn_count >= self._threshold

    async def compress(
        self,
        turns: list[ConversationTurn],
        existing_summary: MemorySummary | None = None,
    ) -> MemorySummary:
        """Generate a compressed summary of conversation turns."""
        if not turns:
            msg = "Cannot compress an empty turn list"
            raise ValueError(msg)

        lines: list[str] = []
        if existing_summary:
            lines.append(f"Existing summary:\n{existing_summary.summary}\n")
        lines.append("Conversation turns to summarize:")
        for turn in turns:
            user = turn.user_message.content
            assistant = turn.assistant_message.content if turn.assistant_message else ""
            lines.append(f"User: {user}\nAssistant: {assistant}")

        response = await self._llm.acomplete(
            CompletionRequest(
                messages=[
                    Message(role=MessageRole.SYSTEM, content=_SUMMARY_PROMPT),
                    Message(role=MessageRole.USER, content="\n".join(lines)),
                ],
                temperature=0.3,
            ),
        )

        first = turns[0]
        return MemorySummary(
            session_id=first.session_id,
            tenant_id=first.tenant_id,
            summary=response.message.content,
            covers_turns=len(turns) + (existing_summary.covers_turns if existing_summary else 0),
        )
