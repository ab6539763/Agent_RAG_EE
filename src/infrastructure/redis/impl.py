"""Redis client and distributed lock implementations."""

from __future__ import annotations

import asyncio
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

import redis.asyncio as aioredis


class RedisClientImpl:
    """Async Redis client wrapping redis.asyncio."""

    def __init__(self, client: aioredis.Redis) -> None:  # type: ignore[type-arg]
        self._client = client

    @classmethod
    async def from_settings(cls, settings: "Settings") -> RedisClientImpl:
        """Create a Redis client from application settings."""
        client = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
        return cls(client)

    async def get(self, key: str) -> str | None:
        value = await self._client.get(key)
        return str(value) if value is not None else None

    async def set(
        self,
        key: str,
        value: str,
        *,
        ex: int | None = None,
        nx: bool = False,
    ) -> bool:
        result = await self._client.set(key, value, ex=ex, nx=nx)
        return bool(result)

    async def delete(self, *keys: str) -> int:
        return int(await self._client.delete(*keys))

    async def exists(self, *keys: str) -> int:
        return int(await self._client.exists(*keys))

    async def expire(self, key: str, seconds: int) -> bool:
        return bool(await self._client.expire(key, seconds))

    async def lpush(self, key: str, *values: str) -> int:
        return int(await self._client.lpush(key, *values))

    async def lrange(self, key: str, start: int, stop: int) -> list[str]:
        result = await self._client.lrange(key, start, stop)
        return [str(v) for v in result]

    async def ltrim(self, key: str, start: int, stop: int) -> bool:
        await self._client.ltrim(key, start, stop)
        return True

    async def hset(self, name: str, mapping: dict[str, str]) -> int:
        return int(await self._client.hset(name, mapping=mapping))

    async def hgetall(self, name: str) -> dict[str, str]:
        result = await self._client.hgetall(name)
        return {str(k): str(v) for k, v in result.items()}

    async def incr(self, key: str) -> int:
        return int(await self._client.incr(key))

    async def ping(self) -> bool:
        return bool(await self._client.ping())

    async def close(self) -> None:
        await self._client.aclose()


class RedisDistributedLock:
    """Redis-based distributed lock using SET NX EX."""

    def __init__(self, redis: RedisClientImpl) -> None:
        self._redis = redis

    @asynccontextmanager
    async def acquire(
        self,
        key: str,
        *,
        timeout: float = 10.0,
        blocking_timeout: float = 5.0,
    ) -> AsyncIterator[bool]:
        """Acquire a distributed lock, yielding True on success."""
        lock_key = f"lock:{key}"
        token = str(uuid.uuid4())
        acquired = False
        deadline = asyncio.get_running_loop().time() + blocking_timeout

        while asyncio.get_running_loop().time() < deadline:
            acquired = await self._redis.set(lock_key, token, ex=int(timeout), nx=True)
            if acquired:
                break
            await asyncio.sleep(0.05)

        try:
            yield acquired
        finally:
            if acquired:
                current = await self._redis.get(lock_key)
                if current == token:
                    await self._redis.delete(lock_key)
