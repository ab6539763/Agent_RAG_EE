"""Redis-backed circuit breaker for LLM providers."""

from __future__ import annotations

import time

from src.core.exceptions import CircuitBreakerOpenError
from src.infrastructure.redis.impl import RedisClientImpl
from src.llm.provider import CircuitBreaker, CircuitState

_KEY_PREFIX = "circuit_breaker:"


class RedisCircuitBreaker(CircuitBreaker):
    """Distributed circuit breaker stored in Redis."""

    def __init__(
        self,
        redis: RedisClientImpl,
        *,
        threshold: int = 5,
        timeout_seconds: int = 60,
    ) -> None:
        self._redis = redis
        self._threshold = threshold
        self._timeout_seconds = timeout_seconds

    def _key(self, provider: str) -> str:
        return f"{_KEY_PREFIX}{provider}"

    async def is_open(self, provider: str) -> bool:
        """Return True if the circuit is open."""
        state = await self.get_state(provider)
        return state == CircuitState.OPEN

    async def record_success(self, provider: str) -> None:
        """Reset failure count and close the circuit."""
        await self._redis.hset(
            self._key(provider),
            {
                "state": CircuitState.CLOSED.value,
                "failure_count": "0",
                "last_failure_at": "0",
            },
        )

    async def record_failure(self, provider: str) -> None:
        """Increment failures and open circuit when threshold is reached."""
        key = self._key(provider)
        data = await self._redis.hgetall(key)
        count = int(data.get("failure_count", "0")) + 1
        now = str(int(time.time()))

        if count >= self._threshold:
            await self._redis.hset(
                key,
                {
                    "state": CircuitState.OPEN.value,
                    "failure_count": str(count),
                    "last_failure_at": now,
                },
            )
        else:
            await self._redis.hset(
                key,
                {
                    "state": CircuitState.CLOSED.value,
                    "failure_count": str(count),
                    "last_failure_at": now,
                },
            )

    async def get_state(self, provider: str) -> CircuitState:
        """Get current circuit state, transitioning OPEN → HALF_OPEN after timeout."""
        key = self._key(provider)
        data = await self._redis.hgetall(key)
        if not data:
            return CircuitState.CLOSED

        state = data.get("state", CircuitState.CLOSED.value)
        if state == CircuitState.OPEN.value:
            last_failure = int(data.get("last_failure_at", "0"))
            if time.time() - last_failure >= self._timeout_seconds:
                await self._redis.hset(key, {"state": CircuitState.HALF_OPEN.value})
                return CircuitState.HALF_OPEN
            return CircuitState.OPEN

        if state == CircuitState.HALF_OPEN.value:
            return CircuitState.HALF_OPEN
        return CircuitState.CLOSED

    async def assert_closed(self, provider: str) -> None:
        """Raise CircuitBreakerOpenError if the circuit is open."""
        if await self.is_open(provider):
            raise CircuitBreakerOpenError(
                f"Circuit breaker open for provider: {provider}",
                details={"provider": provider},
            )
