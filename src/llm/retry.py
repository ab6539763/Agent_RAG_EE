"""Exponential backoff retry policy for LLM calls."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

import structlog

from src.core.exceptions import LLMError, LLMRateLimitError, LLMTimeoutError
from src.llm.provider import RetryPolicy

logger = structlog.get_logger(__name__)
T = TypeVar("T")

_RETRYABLE_EXCEPTIONS = (LLMRateLimitError, LLMTimeoutError, ConnectionError, TimeoutError)


class ExponentialRetryPolicy(RetryPolicy):
    """Retry async operations with exponential backoff."""

    def __init__(
        self,
        *,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
    ) -> None:
        self._max_attempts = max_attempts
        self._base_delay = base_delay
        self._max_delay = max_delay

    async def execute(
        self,
        operation: str,
        coro_factory: Callable[[], Awaitable[T]],
    ) -> T:
        """Execute an async operation with exponential backoff retries."""
        last_error: Exception | None = None

        for attempt in range(1, self._max_attempts + 1):
            try:
                return await coro_factory()
            except _RETRYABLE_EXCEPTIONS as exc:
                last_error = exc
                if attempt >= self._max_attempts:
                    break
                delay = min(self._base_delay * (2 ** (attempt - 1)), self._max_delay)
                logger.warning(
                    "llm.retry",
                    operation=operation,
                    attempt=attempt,
                    delay=delay,
                    error=str(exc),
                )
                await asyncio.sleep(delay)
            except Exception:
                raise

        raise LLMError(
            f"Operation '{operation}' failed after {self._max_attempts} attempts",
            details={"last_error": str(last_error)},
        ) from last_error
