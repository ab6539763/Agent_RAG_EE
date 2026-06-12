"""Redis client interface for caching, sessions, and distributed locks."""

from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class RedisClient(Protocol):
    """Protocol for async Redis operations."""

    async def get(self, key: str) -> str | None:
        """Get a string value by key."""
        ...

    async def set(
        self,
        key: str,
        value: str,
        *,
        ex: int | None = None,
        nx: bool = False,
    ) -> bool:
        """Set a string value with optional TTL and NX flag."""
        ...

    async def delete(self, *keys: str) -> int:
        """Delete one or more keys. Returns count of deleted keys."""
        ...

    async def exists(self, *keys: str) -> int:
        """Return the number of keys that exist."""
        ...

    async def expire(self, key: str, seconds: int) -> bool:
        """Set a timeout on a key."""
        ...

    async def lpush(self, key: str, *values: str) -> int:
        """Push values to the head of a list."""
        ...

    async def lrange(self, key: str, start: int, stop: int) -> list[str]:
        """Get a range of elements from a list."""
        ...

    async def ltrim(self, key: str, start: int, stop: int) -> bool:
        """Trim a list to the specified range."""
        ...

    async def hset(self, name: str, mapping: dict[str, str]) -> int:
        """Set hash fields."""
        ...

    async def hgetall(self, name: str) -> dict[str, str]:
        """Get all fields and values in a hash."""
        ...

    async def ping(self) -> bool:
        """Check Redis connectivity."""
        ...

    async def close(self) -> None:
        """Close the Redis connection pool."""
        ...


class DistributedLock(ABC):
    """Abstract distributed lock using Redis."""

    @abstractmethod
    def acquire(
        self,
        key: str,
        *,
        timeout: float = 10.0,
        blocking_timeout: float = 5.0,
    ) -> AbstractAsyncContextManager[bool]:
        """Acquire a distributed lock as an async context manager.

        Args:
            key: Lock identifier.
            timeout: Lock auto-release timeout in seconds.
            blocking_timeout: Max time to wait for lock acquisition.
        """
        ...
