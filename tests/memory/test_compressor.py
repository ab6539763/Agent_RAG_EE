"""Tests for LLM memory compressor."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from src.core.config import Settings
from src.llm.models import CompletionResponse, Message, MessageRole, TokenUsage
from src.memory.compressor_impl import LLMMemoryCompressor
from src.memory.models import ConversationTurn


@pytest.fixture
def compressor(settings: Settings) -> LLMMemoryCompressor:
    """Compressor with mocked LLM."""
    llm = AsyncMock()
    llm.acomplete = AsyncMock(
        return_value=CompletionResponse(
            message=Message(role=MessageRole.ASSISTANT, content="User discussed testing."),
            model="gpt-4o-mini",
            usage=TokenUsage(),
        ),
    )
    return LLMMemoryCompressor(llm, settings)


def test_should_compress(compressor: LLMMemoryCompressor, settings: Settings) -> None:
    """Compression triggers at threshold."""
    assert compressor.should_compress(settings.agent_compress_threshold) is True
    assert compressor.should_compress(1) is False


@pytest.mark.asyncio
async def test_compress_turns(compressor: LLMMemoryCompressor) -> None:
    """Compressor should return a summary."""
    from uuid import uuid4

    turns = [
        ConversationTurn(
            turn_id=uuid4(),
            session_id="s1",
            tenant_id="t1",
            user_message=Message(role=MessageRole.USER, content="hello"),
            assistant_message=Message(role=MessageRole.ASSISTANT, content="hi"),
        ),
    ]
    summary = await compressor.compress(turns)
    assert summary.session_id == "s1"
    assert "testing" in summary.summary
