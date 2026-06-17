"""Shared pytest fixtures."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from typing import Any

import pytest

from src.core.config import Settings, get_settings
from src.infrastructure.redis.impl import RedisClientImpl


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> None:
    """Clear settings LRU cache between tests."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings() -> Settings:
    """Return test settings with deterministic secrets."""
    os.environ["SECRET_KEY"] = "test-secret-key-for-unit-tests-32chars"
    os.environ["ALLOWED_API_KEYS"] = '["test-api-key"]'
    os.environ["APP_ENV"] = "development"
    get_settings.cache_clear()
    return get_settings()


class InMemoryRedis:
    """Minimal async Redis mock for unit tests."""

    def __init__(self) -> None:
        self._kv: dict[str, str] = {}
        self._hashes: dict[str, dict[str, str]] = {}
        self._lists: dict[str, list[str]] = {}

    async def get(self, key: str) -> str | None:
        return self._kv.get(key)

    async def set(
        self,
        key: str,
        value: str,
        *,
        ex: int | None = None,
        nx: bool = False,
    ) -> bool:
        if nx and key in self._kv:
            return False
        self._kv[key] = value
        return True

    async def delete(self, *keys: str) -> int:
        count = 0
        for key in keys:
            if key in self._kv:
                del self._kv[key]
                count += 1
            if key in self._hashes:
                del self._hashes[key]
                count += 1
            if key in self._lists:
                del self._lists[key]
                count += 1
        return count

    async def exists(self, *keys: str) -> int:
        return sum(1 for key in keys if key in self._kv or key in self._hashes)

    async def expire(self, key: str, seconds: int) -> bool:
        return key in self._kv

    async def lpush(self, key: str, *values: str) -> int:
        self._lists.setdefault(key, [])
        for value in reversed(values):
            self._lists[key].insert(0, value)
        return len(self._lists[key])

    async def lrange(self, key: str, start: int, stop: int) -> list[str]:
        items = self._lists.get(key, [])
        if stop == -1:
            return items[start:]
        return items[start : stop + 1]

    async def ltrim(self, key: str, start: int, stop: int) -> bool:
        items = self._lists.get(key, [])
        self._lists[key] = items[start : stop + 1]
        return True

    async def hset(self, name: str, mapping: dict[str, str]) -> int:
        self._hashes.setdefault(name, {})
        self._hashes[name].update(mapping)
        return len(mapping)

    async def hgetall(self, name: str) -> dict[str, str]:
        return dict(self._hashes.get(name, {}))

    async def incr(self, key: str) -> int:
        current = int(self._kv.get(key, "0"))
        current += 1
        self._kv[key] = str(current)
        return current

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        return None


@pytest.fixture
def in_memory_redis() -> InMemoryRedis:
    """Provide an in-memory Redis mock."""
    return InMemoryRedis()


@pytest.fixture
def redis_client(in_memory_redis: InMemoryRedis) -> RedisClientImpl:
    """Wrap in-memory Redis as RedisClientImpl."""
    return RedisClientImpl(in_memory_redis)  # type: ignore[arg-type]
