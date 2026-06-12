"""LLM domain models for messages, completions, and tool calls."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class MessageRole(StrEnum):
    """Role of a message in a conversation."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ToolCall(BaseModel):
    """A tool invocation requested by the LLM."""

    id: str
    name: str
    arguments: dict[str, Any]


class Message(BaseModel):
    """A single message in an LLM conversation."""

    role: MessageRole
    content: str
    name: str | None = Field(default=None, description="Tool name when role=tool")
    tool_call_id: str | None = Field(default=None, description="Reference to a tool call")
    tool_calls: list[ToolCall] | None = Field(
        default=None,
        description="Tool calls requested by the assistant",
    )


class ToolDefinition(BaseModel):
    """Schema definition for a tool available to the LLM."""

    name: str
    description: str
    parameters: dict[str, Any] = Field(description="JSON Schema for tool parameters")


class TokenUsage(BaseModel):
    """Token consumption for a single LLM request."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


class CompletionRequest(BaseModel):
    """Request to generate a completion from the LLM."""

    messages: list[Message]
    model: str | None = Field(default=None, description="Override default model")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int | None = None
    tools: list[ToolDefinition] | None = None
    tool_choice: Literal["auto", "none", "required"] | str = "auto"
    stop: list[str] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class CompletionResponse(BaseModel):
    """Response from a non-streaming LLM completion."""

    message: Message
    model: str
    usage: TokenUsage
    finish_reason: str | None = None


class StreamChunk(BaseModel):
    """A single chunk from a streaming LLM response."""

    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    finish_reason: str | None = None
    usage: TokenUsage | None = None


class EmbeddingRequest(BaseModel):
    """Request to generate embeddings for text inputs."""

    texts: list[str]
    model: str | None = None


class EmbeddingResponse(BaseModel):
    """Response containing embedding vectors."""

    embeddings: list[list[float]]
    model: str
    usage: TokenUsage
