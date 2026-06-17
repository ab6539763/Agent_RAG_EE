"""Redis-backed short-term conversation memory."""

from __future__ import annotations

import json

from src.infrastructure.redis.impl import RedisClientImpl
from src.memory.models import ConversationTurn
from src.memory.store import ShortTermMemory


def _turns_key(tenant_id: str, session_id: str) -> str:
    return f"memory:stm:{tenant_id}:{session_id}:turns"


class RedisShortTermMemory(ShortTermMemory):
    """Store recent conversation turns in a Redis list with TTL."""

    def __init__(self, redis: RedisClientImpl, *, ttl: int = 86400) -> None:
        self._redis = redis
        self._ttl = ttl

    async def add_turn(self, turn: ConversationTurn) -> None:
        """Append a turn to the session list."""
        key = _turns_key(turn.tenant_id, turn.session_id)
        payload = turn.model_dump_json()
        await self._redis.lpush(key, payload)
        await self._redis.expire(key, self._ttl)

    async def get_recent_turns(
        self,
        session_id: str,
        tenant_id: str,
        *,
        limit: int | None = None,
    ) -> list[ConversationTurn]:
        """Return recent turns oldest-first."""
        key = _turns_key(tenant_id, session_id)
        stop = (limit - 1) if limit is not None else -1
        raw_items = await self._redis.lrange(key, 0, stop)
        turns = [ConversationTurn.model_validate_json(item) for item in raw_items]
        turns.reverse()
        return turns

    async def get_turn_count(self, session_id: str, tenant_id: str) -> int:
        """Return number of stored turns."""
        key = _turns_key(tenant_id, session_id)
        items = await self._redis.lrange(key, 0, -1)
        return len(items)

    async def clear(self, session_id: str, tenant_id: str) -> None:
        """Delete all turns for a session."""
        await self._redis.delete(_turns_key(tenant_id, session_id))

    async def trim(self, session_id: str, tenant_id: str, keep: int) -> int:
        """Keep only the most recent N turns."""
        key = _turns_key(tenant_id, session_id)
        total = await self.get_turn_count(session_id, tenant_id)
        if total <= keep:
            return 0
        await self._redis.ltrim(key, 0, keep - 1)
        return total - keep
