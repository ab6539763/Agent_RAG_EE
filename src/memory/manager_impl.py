"""Default memory manager orchestrating all memory subsystems."""

from __future__ import annotations

from uuid import uuid4

from src.core.config import Settings
from src.llm.models import EmbeddingRequest, Message, MessageRole
from src.llm.provider import LLMProvider
from src.memory.compressor import MemoryCompressor
from src.memory.manager import ConversationContext, MemoryManager
from src.memory.models import ConversationTurn, MemoryChunk, MemorySummary
from src.memory.store import LongTermMemory, ShortTermMemory


class DefaultMemoryManager(MemoryManager):
    """Orchestrates short-term, long-term, and compressed memory."""

    def __init__(
        self,
        *,
        short_term: ShortTermMemory,
        long_term: LongTermMemory,
        compressor: MemoryCompressor,
        llm: LLMProvider,
        settings: Settings,
    ) -> None:
        self._short_term = short_term
        self._long_term = long_term
        self._compressor = compressor
        self._llm = llm
        self._settings = settings
        self._keep_after_compress = 5

    async def load_context(
        self,
        session_id: str,
        tenant_id: str,
        *,
        query: str | None = None,
    ) -> ConversationContext:
        """Assemble conversation context from all memory layers."""
        summary = await self._long_term.get_summary(session_id, tenant_id)
        recent_turns = await self._short_term.get_recent_turns(
            session_id,
            tenant_id,
            limit=self._settings.agent_short_term_memory_turns,
        )
        retrieved: list[MemoryChunk] = []
        if query:
            retrieved = await self.search_relevant(
                query,
                tenant_id,
                session_id=session_id,
            )

        messages = self._assemble_messages(summary, recent_turns, retrieved)
        return ConversationContext(
            session_id=session_id,
            tenant_id=tenant_id,
            summary=summary.summary if summary else None,
            recent_turns=recent_turns,
            retrieved_memories=retrieved,
            messages=messages,
        )

    async def save_turn(self, turn: ConversationTurn) -> None:
        """Persist a turn and trigger compression when needed."""
        await self._short_term.add_turn(turn)
        await self._store_long_term_chunk(turn)

        count = await self._short_term.get_turn_count(turn.session_id, turn.tenant_id)
        if self._compressor.should_compress(count):
            await self._compress_session(turn.session_id, turn.tenant_id)

    async def search_relevant(
        self,
        query: str,
        tenant_id: str,
        *,
        session_id: str | None = None,
        top_k: int = 5,
    ) -> list[MemoryChunk]:
        """Search long-term memory by semantic similarity."""
        embedding = await self._embed_text(query)
        return await self._long_term.search(
            embedding,
            tenant_id=tenant_id,
            session_id=session_id,
            top_k=top_k,
        )

    async def clear_session(self, session_id: str, tenant_id: str) -> None:
        """Clear short-term and long-term memory for a session."""
        await self._short_term.clear(session_id, tenant_id)
        await self._long_term.delete_session(session_id, tenant_id)

    async def _store_long_term_chunk(self, turn: ConversationTurn) -> None:
        """Extract and store a vector memory chunk from a turn."""
        assistant = turn.assistant_message.content if turn.assistant_message else ""
        content = f"User: {turn.user_message.content}\nAssistant: {assistant}"
        embedding = await self._embed_text(content)
        chunk = MemoryChunk(
            id=uuid4(),
            session_id=turn.session_id,
            tenant_id=turn.tenant_id,
            content=content,
            embedding=embedding,
            metadata={"turn_id": str(turn.turn_id)},
        )
        await self._long_term.store(chunk)

    async def _compress_session(self, session_id: str, tenant_id: str) -> None:
        """Compress older turns and trim short-term memory."""
        all_turns = await self._short_term.get_recent_turns(session_id, tenant_id)
        if len(all_turns) <= self._keep_after_compress:
            return

        to_compress = all_turns[: -self._keep_after_compress]
        existing = await self._long_term.get_summary(session_id, tenant_id)
        summary = await self._compressor.compress(to_compress, existing)
        await self._long_term.store_summary(summary)
        await self._short_term.trim(session_id, tenant_id, self._keep_after_compress)

    async def _embed_text(self, text: str) -> list[float]:
        """Generate embedding vector for text."""
        response = await self._llm.aembed(EmbeddingRequest(texts=[text]))
        return response.embeddings[0]

    def _assemble_messages(
        self,
        summary: MemorySummary | None,
        turns: list[ConversationTurn],
        memories: list[MemoryChunk],
    ) -> list[Message]:
        """Build LLM-ready message list from memory layers."""
        messages: list[Message] = []

        if summary is not None:
            messages.append(
                Message(
                    role=MessageRole.SYSTEM,
                    content=f"Conversation summary:\n{summary.summary}",
                ),
            )

        for mem in memories:
            messages.append(
                Message(
                    role=MessageRole.SYSTEM,
                    content=f"Relevant memory (score={mem.score:.2f}):\n{mem.content}",
                ),
            )

        for turn in turns:
            messages.append(turn.user_message)
            if turn.assistant_message:
                messages.append(turn.assistant_message)

        return messages
