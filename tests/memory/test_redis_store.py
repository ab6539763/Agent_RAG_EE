"""Tests for Redis short-term memory."""

from __future__ import annotations

from uuid import uuid4

import pytest

from src.llm.models import Message, MessageRole
from src.memory.models import ConversationTurn
from src.memory.redis_store import RedisShortTermMemory


@pytest.mark.asyncio
async def test_add_and_get_turns(redis_client) -> None:
    """Turns should be stored and retrieved in order."""
    store = RedisShortTermMemory(redis_client, ttl=3600)
    turn = ConversationTurn(
        turn_id=uuid4(),
        session_id="s1",
        tenant_id="t1",
        user_message=Message(role=MessageRole.USER, content="hello"),
        assistant_message=Message(role=MessageRole.ASSISTANT, content="hi"),
    )
    await store.add_turn(turn)
    turns = await store.get_recent_turns("s1", "t1")
    assert len(turns) == 1
    assert turns[0].user_message.content == "hello"


@pytest.mark.asyncio
async def test_trim_turns(redis_client) -> None:
    """Trim should keep only recent turns."""
    store = RedisShortTermMemory(redis_client, ttl=3600)
    for i in range(5):
        await store.add_turn(
            ConversationTurn(
                turn_id=uuid4(),
                session_id="s1",
                tenant_id="t1",
                user_message=Message(role=MessageRole.USER, content=f"msg-{i}"),
            ),
        )
    removed = await store.trim("s1", "t1", keep=2)
    assert removed == 3
    assert await store.get_turn_count("s1", "t1") == 2


@pytest.mark.asyncio
async def test_clear_session(redis_client) -> None:
    """Clear should remove all turns."""
    store = RedisShortTermMemory(redis_client, ttl=3600)
    await store.add_turn(
        ConversationTurn(
            turn_id=uuid4(),
            session_id="s1",
            tenant_id="t1",
            user_message=Message(role=MessageRole.USER, content="x"),
        ),
    )
    await store.clear("s1", "t1")
    assert await store.get_turn_count("s1", "t1") == 0
