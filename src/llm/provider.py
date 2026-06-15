"""LLM provider, retry policy, and circuit breaker interfaces."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable
from enum import StrEnum
from typing import TypeVar

from src.llm.models import (
    CompletionRequest,
    CompletionResponse,
    EmbeddingRequest,
    EmbeddingResponse,
    StreamChunk,
)

T = TypeVar("T")


class CircuitState(StrEnum):
    """Circuit breaker states."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class RetryPolicy(ABC):
    """Abstract retry policy with exponential backoff for LLM calls."""

    @abstractmethod
    async def execute(
        self,
        operation: str,
        coro_factory: Callable[[], Awaitable[T]],
    ) -> T:
        """Execute an async operation with retry logic.

        Args:
            operation: Descriptive name for logging/tracing.
            coro_factory: Callable that returns a new awaitable on each attempt.

        Returns:
            The result of the successful operation.

        Raises:
            LLMError: After all retry attempts are exhausted.
        """
        ...


class CircuitBreaker(ABC):
    """Abstract circuit breaker to prevent cascading LLM failures."""

    @abstractmethod
    async def is_open(self, provider: str) -> bool:
        """Return True if the circuit is open (rejecting requests)."""
        ...

    @abstractmethod
    async def record_success(self, provider: str) -> None:
        """Record a successful call, potentially closing the circuit."""
        ...

    @abstractmethod
    async def record_failure(self, provider: str) -> None:
        """Record a failed call, potentially opening the circuit."""
        ...

    @abstractmethod
    async def get_state(self, provider: str) -> CircuitState:
        """Get the current circuit state for a provider."""
        ...


class LLMProvider(ABC):
    """Abstract LLM provider supporting multiple backends via LiteLLM.

  Implementations must be fully async and support streaming.
    """

    @abstractmethod
    async def acomplete(self, request: CompletionRequest) -> CompletionResponse:
        """Generate a non-streaming completion.

        Args:
            request: Completion parameters including messages and tools.

        Returns:
            Complete response with message and token usage.

        Raises:
            LLMError: On provider errors.
            LLMTimeoutError: On timeout.
            LLMRateLimitError: On rate limiting.
            CircuitBreakerOpenError: When circuit is open.
        """
        ...

    @abstractmethod
    async def astream(self, request: CompletionRequest) -> AsyncIterator[StreamChunk]:
        """Generate a streaming completion.

        Yields:
            StreamChunk objects with incremental content.
        """
        ...

    @abstractmethod
    async def aembed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Generate embedding vectors for input texts.

        Args:
            request: Texts to embed and optional model override.

        Returns:
            Embedding vectors with dimension matching the model.
        """
        ...

    @property
    @abstractmethod
    def default_model(self) -> str:
        """Return the configured default model identifier."""
        ...

    @property
    @abstractmethod
    def embedding_model(self) -> str:
        """Return the configured default embedding model identifier."""
        ...
