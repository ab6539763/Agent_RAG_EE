"""Tests for LiteLLM provider (all LLM calls mocked)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import CircuitBreakerOpenError, LLMError
from src.llm.circuit_breaker import RedisCircuitBreaker
from src.llm.litellm_provider import LiteLLMProvider, _parse_completion_response
from src.llm.models import CompletionRequest, EmbeddingRequest, Message, MessageRole
from src.llm.retry import ExponentialRetryPolicy


@pytest.fixture
def llm_provider(settings, redis_client) -> LiteLLMProvider:
    """Create LiteLLM provider with mocked dependencies."""
    retry = ExponentialRetryPolicy(max_attempts=2, base_delay=0.01)
    breaker = RedisCircuitBreaker(redis_client, threshold=5, timeout_seconds=60)
    return LiteLLMProvider(settings, retry, breaker)


@pytest.mark.asyncio
async def test_acomplete_success(llm_provider: LiteLLMProvider) -> None:
    """acomplete should parse LiteLLM response."""
    mock_response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(role="assistant", content="Hello!", tool_calls=None),
                finish_reason="stop",
            )
        ],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
    )

    with patch("src.llm.litellm_provider.litellm.acompletion", new_callable=AsyncMock) as mock:
        mock.return_value = mock_response
        request = CompletionRequest(
            messages=[Message(role=MessageRole.USER, content="Hi")],
        )
        response = await llm_provider.acomplete(request)

    assert response.message.content == "Hello!"
    assert response.usage.total_tokens == 15
    mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_acomplete_rate_limit(llm_provider: LiteLLMProvider) -> None:
    """Rate limit from LiteLLM should be retried and eventually raise LLMError."""
    from litellm.exceptions import RateLimitError

    with patch("src.llm.litellm_provider.litellm.acompletion", new_callable=AsyncMock) as mock:
        mock.side_effect = RateLimitError("rate limited", "openai", "gpt-4o")
        request = CompletionRequest(
            messages=[Message(role=MessageRole.USER, content="Hi")],
        )
        with pytest.raises(LLMError, match="failed after"):
            await llm_provider.acomplete(request)


@pytest.mark.asyncio
async def test_aembed_success(llm_provider: LiteLLMProvider) -> None:
    """aembed should return embedding vectors."""
    mock_response = SimpleNamespace(
        data=[SimpleNamespace(embedding=[0.1, 0.2, 0.3])],
        usage=SimpleNamespace(prompt_tokens=5, total_tokens=5),
    )

    with patch("src.llm.litellm_provider.litellm.aembedding", new_callable=AsyncMock) as mock:
        mock.return_value = mock_response
        response = await llm_provider.aembed(EmbeddingRequest(texts=["hello"]))

    assert response.embeddings == [[0.1, 0.2, 0.3]]
    assert response.model == llm_provider.embedding_model


@pytest.mark.asyncio
async def test_astream_yields_chunks(llm_provider: LiteLLMProvider) -> None:
    """astream should yield StreamChunk objects."""
    chunk = SimpleNamespace(
        choices=[
            SimpleNamespace(
                delta=SimpleNamespace(content="Hi", tool_calls=None),
                finish_reason=None,
            )
        ]
    )

    async def mock_stream() -> object:
        yield chunk

    with patch("src.llm.litellm_provider.litellm.acompletion", new_callable=AsyncMock) as mock:
        mock.return_value = mock_stream()
        request = CompletionRequest(
            messages=[Message(role=MessageRole.USER, content="Hi")],
        )
        chunks = [c async for c in llm_provider.astream(request)]

    assert len(chunks) == 1
    assert chunks[0].content == "Hi"


@pytest.mark.asyncio
async def test_astream_error_records_failure(llm_provider: LiteLLMProvider) -> None:
    """astream should record circuit breaker failure on error."""
    with patch("src.llm.litellm_provider.litellm.acompletion", new_callable=AsyncMock) as mock:
        mock.side_effect = RuntimeError("stream failed")
        request = CompletionRequest(
            messages=[Message(role=MessageRole.USER, content="Hi")],
        )
        with pytest.raises(LLMError):
            async for _ in llm_provider.astream(request):
                pass


@pytest.mark.asyncio
async def test_acomplete_circuit_open(llm_provider: LiteLLMProvider, redis_client) -> None:
    """acomplete should reject when circuit breaker is open."""
    breaker = RedisCircuitBreaker(redis_client, threshold=1, timeout_seconds=60)
    provider = LiteLLMProvider(
        llm_provider._settings,
        llm_provider._retry,
        breaker,
    )
    await breaker.record_failure("openai/gpt-4o-mini")
    request = CompletionRequest(
        messages=[Message(role=MessageRole.USER, content="Hi")],
    )
    with pytest.raises(CircuitBreakerOpenError):
        await provider.acomplete(request)


def test_parse_completion_with_tool_calls() -> None:
    """Parser should handle tool calls in response."""
    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    role="assistant",
                    content="",
                    tool_calls=[
                        SimpleNamespace(
                            id="call_1",
                            function=SimpleNamespace(
                                name="search",
                                arguments='{"query": "test"}',
                            ),
                        )
                    ],
                ),
                finish_reason="tool_calls",
            )
        ],
        usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1, total_tokens=2),
    )
    parsed = _parse_completion_response(response, "gpt-4o")
    assert parsed.message.tool_calls is not None
    assert parsed.message.tool_calls[0].name == "search"
    assert parsed.message.tool_calls[0].arguments == {"query": "test"}
