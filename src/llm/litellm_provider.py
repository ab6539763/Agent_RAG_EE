"""LiteLLM-backed LLM provider implementation."""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator, Callable
from typing import Any

import litellm
import structlog
from litellm.exceptions import RateLimitError, Timeout as LiteLLMTimeout

from src.core.config import Settings
from src.core.exceptions import (
    CircuitBreakerOpenError,
    LLMError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from src.llm.circuit_breaker import RedisCircuitBreaker
from src.llm.models import (
    CompletionRequest,
    CompletionResponse,
    EmbeddingRequest,
    EmbeddingResponse,
    Message,
    MessageRole,
    StreamChunk,
    TokenUsage,
    ToolCall,
    ToolDefinition,
)
from src.llm.provider import LLMProvider
from src.llm.retry import ExponentialRetryPolicy

logger = structlog.get_logger(__name__)


class LiteLLMProvider(LLMProvider):
    """LLM provider using LiteLLM with retry and circuit breaker."""

    def __init__(
        self,
        settings: Settings,
        retry_policy: ExponentialRetryPolicy,
        circuit_breaker: RedisCircuitBreaker,
    ) -> None:
        self._settings = settings
        self._retry = retry_policy
        self._circuit_breaker = circuit_breaker
        self._configure_api_keys(settings)

    @property
    def default_model(self) -> str:
        return self._settings.llm_default_model

    @property
    def embedding_model(self) -> str:
        return self._settings.llm_embedding_model

    async def acomplete(self, request: CompletionRequest) -> CompletionResponse:
        """Generate a non-streaming completion via LiteLLM."""
        model = request.model or self.default_model
        await self._circuit_breaker.assert_closed(model)

        async def _call() -> CompletionResponse:
            try:
                response = await litellm.acompletion(
                    model=model,
                    messages=_to_litellm_messages(request.messages),
                    temperature=request.temperature,
                    max_tokens=request.max_tokens,
                    tools=_to_litellm_tools(request.tools),
                    tool_choice=request.tool_choice if request.tools else None,
                    stop=request.stop,
                    api_base=self._settings.vllm_api_base,
                )
            except RateLimitError as exc:
                raise LLMRateLimitError(str(exc)) from exc
            except LiteLLMTimeout as exc:
                raise LLMTimeoutError(str(exc)) from exc
            except CircuitBreakerOpenError:
                raise
            except Exception as exc:
                await self._circuit_breaker.record_failure(model)
                raise LLMError(str(exc)) from exc

            await self._circuit_breaker.record_success(model)
            return _parse_completion_response(response, model)

        return await self._retry.execute(f"acomplete:{model}", _call)

    async def astream(self, request: CompletionRequest) -> AsyncIterator[StreamChunk]:
        """Generate a streaming completion via LiteLLM."""
        model = request.model or self.default_model
        await self._circuit_breaker.assert_closed(model)

        try:
            response = await litellm.acompletion(
                model=model,
                messages=_to_litellm_messages(request.messages),
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                tools=_to_litellm_tools(request.tools),
                tool_choice=request.tool_choice if request.tools else None,
                stop=request.stop,
                stream=True,
                api_base=self._settings.vllm_api_base,
            )
            async for chunk in response:
                yield _parse_stream_chunk(chunk)
            await self._circuit_breaker.record_success(model)
        except RateLimitError as exc:
            raise LLMRateLimitError(str(exc)) from exc
        except LiteLLMTimeout as exc:
            raise LLMTimeoutError(str(exc)) from exc
        except Exception as exc:
            await self._circuit_breaker.record_failure(model)
            raise LLMError(str(exc)) from exc

    async def aembed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Generate embeddings via LiteLLM."""
        model = request.model or self.embedding_model
        await self._circuit_breaker.assert_closed(model)

        async def _call() -> EmbeddingResponse:
            try:
                response = await litellm.aembedding(
                    model=model,
                    input=request.texts,
                    api_base=self._settings.vllm_api_base,
                )
            except RateLimitError as exc:
                raise LLMRateLimitError(str(exc)) from exc
            except LiteLLMTimeout as exc:
                raise LLMTimeoutError(str(exc)) from exc
            except Exception as exc:
                await self._circuit_breaker.record_failure(model)
                raise LLMError(str(exc)) from exc

            await self._circuit_breaker.record_success(model)
            embeddings = []
            for item in response.data:
                embedding = getattr(item, "embedding", None)
                if embedding is None and isinstance(item, dict):
                    embedding = item["embedding"]
                embeddings.append(list(embedding))
            usage = TokenUsage(
                input_tokens=getattr(response.usage, "prompt_tokens", 0) or 0,
                total_tokens=getattr(response.usage, "total_tokens", 0) or 0,
            )
            return EmbeddingResponse(embeddings=embeddings, model=model, usage=usage)

        return await self._retry.execute(f"aembed:{model}", _call)

    def _configure_api_keys(self, settings: Settings) -> None:
        """Set provider API keys in environment for LiteLLM."""
        if settings.openai_api_key:
            os.environ["OPENAI_API_KEY"] = settings.openai_api_key
        if settings.anthropic_api_key:
            os.environ["ANTHROPIC_API_KEY"] = settings.anthropic_api_key
        litellm.suppress_debug_info = True


def _to_litellm_messages(messages: list[Message]) -> list[dict[str, Any]]:
    """Convert domain messages to LiteLLM/OpenAI format."""
    result: list[dict[str, Any]] = []
    for msg in messages:
        entry: dict[str, Any] = {
            "role": msg.role.value,
            "content": msg.content,
        }
        if msg.name:
            entry["name"] = msg.name
        if msg.tool_call_id:
            entry["tool_call_id"] = msg.tool_call_id
        if msg.tool_calls:
            entry["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": json.dumps(tc.arguments),
                    },
                }
                for tc in msg.tool_calls
            ]
        result.append(entry)
    return result


def _to_litellm_tools(tools: list[ToolDefinition] | None) -> list[dict[str, Any]] | None:
    """Convert tool definitions to LiteLLM function calling format."""
    if not tools:
        return None
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            },
        }
        for tool in tools
    ]


def _parse_completion_response(response: Any, model: str) -> CompletionResponse:
    """Parse LiteLLM response into domain CompletionResponse."""
    choice = response.choices[0]
    message_data = choice.message
    tool_calls: list[ToolCall] | None = None

    if getattr(message_data, "tool_calls", None):
        tool_calls = []
        for tc in message_data.tool_calls:
            args = tc.function.arguments
            if isinstance(args, str):
                args = json.loads(args)
            tool_calls.append(
                ToolCall(
                    id=tc.id,
                    name=tc.function.name,
                    arguments=args,
                )
            )

    message = Message(
        role=MessageRole(message_data.role),
        content=message_data.content or "",
        tool_calls=tool_calls,
    )
    usage = TokenUsage(
        input_tokens=getattr(response.usage, "prompt_tokens", 0) or 0,
        output_tokens=getattr(response.usage, "completion_tokens", 0) or 0,
        total_tokens=getattr(response.usage, "total_tokens", 0) or 0,
    )
    return CompletionResponse(
        message=message,
        model=model,
        usage=usage,
        finish_reason=choice.finish_reason,
    )


def _parse_stream_chunk(chunk: Any) -> StreamChunk:
    """Parse a LiteLLM streaming chunk."""
    if not chunk.choices:
        return StreamChunk()
    delta = chunk.choices[0].delta
    content = getattr(delta, "content", None)
    finish_reason = chunk.choices[0].finish_reason

    tool_calls: list[ToolCall] | None = None
    if getattr(delta, "tool_calls", None):
        tool_calls = []
        for tc in delta.tool_calls:
            args: dict[str, Any] = {}
            if tc.function and tc.function.arguments:
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {"raw": tc.function.arguments}
            tool_calls.append(
                ToolCall(
                    id=tc.id or "",
                    name=tc.function.name if tc.function else "",
                    arguments=args,
                )
            )

    return StreamChunk(content=content, tool_calls=tool_calls, finish_reason=finish_reason)
