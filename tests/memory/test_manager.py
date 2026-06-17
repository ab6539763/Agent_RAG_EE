"""Tests for memory manager."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.core.config import Settings
from src.llm.models import EmbeddingResponse, Message, MessageRole, TokenUsage
from src.memory.manager_impl import DefaultMemoryManager
from src.memory.models import ConversationTurn, MemorySummary
from src.memory.redis_store import RedisShortTermMemory


@pytest.fixture
def memory_manager(redis_client, settings: Settings) -> DefaultMemoryManager:
    """Memory manager with mocked long-term and LLM."""
    short_term = RedisShortTermMemory(redis_client, ttl=3600)
    long_term = AsyncMock()
    long_term.get_summary = AsyncMock(return_value=None)
    long_term.store = AsyncMock()
    long_term.store_summary = AsyncMock()
    long_term.search = AsyncMock(return_value=[])
    long_term.delete_session = AsyncMock(return_value=0)

    compressor = AsyncMock()
    compressor.should_compress = MagicMock(return_value=False)

    llm = AsyncMock()
    llm.aembed = AsyncMock(
        return_value=EmbeddingResponse(
            embeddings=[[0.1] * 1536],
            model="embed",
            usage=TokenUsage(),
        ),
    )

    return DefaultMemoryManager(
        short_term=short_term,
        long_term=long_term,
        compressor=compressor,
        llm=llm,
        settings=settings,
    )


@pytest.mark.asyncio
async def test_save_and_load_context(memory_manager: DefaultMemoryManager) -> None:
    """Saving a turn should make it available in context."""
    turn = ConversationTurn(
        turn_id=uuid4(),
        session_id="s1",
        tenant_id="t1",
        user_message=Message(role=MessageRole.USER, content="hello"),
        assistant_message=Message(role=MessageRole.ASSISTANT, content="hi there"),
    )
    await memory_manager.save_turn(turn)
    ctx = await memory_manager.load_context("s1", "t1")
    assert len(ctx.recent_turns) == 1
    assert len(ctx.messages) == 2


@pytest.mark.asyncio
async def test_load_context_with_summary(memory_manager: DefaultMemoryManager) -> None:
    """Summary should appear in assembled messages."""
    memory_manager._long_term.get_summary = AsyncMock(  # type: ignore[attr-defined]
        return_value=MemorySummary(
            session_id="s1",
            tenant_id="t1",
            summary="Previous discussion about AI.",
            covers_turns=5,
        ),
    )
    ctx = await memory_manager.load_context("s1", "t1")
    assert ctx.summary == "Previous discussion about AI."
    assert ctx.messages[0].role == MessageRole.SYSTEM
