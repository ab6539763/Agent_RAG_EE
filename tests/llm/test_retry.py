"""Tests for exponential retry policy."""

from __future__ import annotations

import pytest

from src.core.exceptions import LLMError, LLMRateLimitError
from src.llm.retry import ExponentialRetryPolicy


@pytest.mark.asyncio
async def test_retry_succeeds_first_attempt() -> None:
    """Successful call should not retry."""
    policy = ExponentialRetryPolicy(max_attempts=3, base_delay=0.01)
    calls = 0

    async def factory() -> str:
        nonlocal calls
        calls += 1
        return "ok"

    result = await policy.execute("test", factory)
    assert result == "ok"
    assert calls == 1


@pytest.mark.asyncio
async def test_retry_on_rate_limit() -> None:
    """Rate limit errors should trigger retries."""
    policy = ExponentialRetryPolicy(max_attempts=3, base_delay=0.01)
    calls = 0

    async def factory() -> str:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise LLMRateLimitError("rate limited")
        return "ok"

    result = await policy.execute("test", factory)
    assert result == "ok"
    assert calls == 3


@pytest.mark.asyncio
async def test_retry_exhausted() -> None:
    """Exhausted retries should raise LLMError."""
    policy = ExponentialRetryPolicy(max_attempts=2, base_delay=0.01)

    async def factory() -> str:
        raise LLMRateLimitError("rate limited")

    with pytest.raises(LLMError, match="failed after 2 attempts"):
        await policy.execute("test", factory)
