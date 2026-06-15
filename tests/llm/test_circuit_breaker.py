"""Tests for Redis circuit breaker."""

from __future__ import annotations

import time

import pytest

from src.core.exceptions import CircuitBreakerOpenError
from src.llm.circuit_breaker import RedisCircuitBreaker
from src.llm.provider import CircuitState


@pytest.mark.asyncio
async def test_circuit_closed_by_default(redis_client) -> None:
    """New provider should have closed circuit."""
    breaker = RedisCircuitBreaker(redis_client, threshold=3, timeout_seconds=60)
    assert await breaker.get_state("openai/gpt-4o") == CircuitState.CLOSED
    assert await breaker.is_open("openai/gpt-4o") is False


@pytest.mark.asyncio
async def test_circuit_opens_after_threshold(redis_client) -> None:
    """Circuit should open after threshold failures."""
    breaker = RedisCircuitBreaker(redis_client, threshold=3, timeout_seconds=60)
    for _ in range(3):
        await breaker.record_failure("test-model")
    assert await breaker.get_state("test-model") == CircuitState.OPEN
    assert await breaker.is_open("test-model") is True


@pytest.mark.asyncio
async def test_circuit_assert_closed_raises(redis_client) -> None:
    """assert_closed should raise when circuit is open."""
    breaker = RedisCircuitBreaker(redis_client, threshold=1, timeout_seconds=60)
    await breaker.record_failure("test-model")
    with pytest.raises(CircuitBreakerOpenError):
        await breaker.assert_closed("test-model")


@pytest.mark.asyncio
async def test_circuit_resets_on_success(redis_client) -> None:
    """Success should reset failure count and close circuit."""
    breaker = RedisCircuitBreaker(redis_client, threshold=3, timeout_seconds=60)
    await breaker.record_failure("test-model")
    await breaker.record_failure("test-model")
    await breaker.record_success("test-model")
    assert await breaker.get_state("test-model") == CircuitState.CLOSED


@pytest.mark.asyncio
async def test_circuit_half_open_after_timeout(redis_client, in_memory_redis) -> None:
    """Circuit should transition to half-open after timeout."""
    breaker = RedisCircuitBreaker(redis_client, threshold=1, timeout_seconds=1)
    await breaker.record_failure("test-model")
    assert await breaker.get_state("test-model") == CircuitState.OPEN

    # Simulate timeout elapsed
    key = "circuit_breaker:test-model"
    data = await in_memory_redis.hgetall(key)
    old_time = str(int(time.time()) - 2)
    await in_memory_redis.hset(key, {**data, "last_failure_at": old_time})

    assert await breaker.get_state("test-model") == CircuitState.HALF_OPEN
