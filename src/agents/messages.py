"""Message converters between domain models and LangChain messages."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

from src.llm.models import Message, MessageRole, ToolCall


def to_langchain_message(message: Message) -> BaseMessage:
    """Convert a domain Message to a LangChain BaseMessage."""
    if message.role == MessageRole.SYSTEM:
        return SystemMessage(content=message.content)
    if message.role == MessageRole.USER:
        return HumanMessage(content=message.content)
    if message.role == MessageRole.TOOL:
        return ToolMessage(
            content=message.content,
            tool_call_id=message.tool_call_id or "",
            name=message.name or "",
        )
    # ASSISTANT
    tool_calls_lc: list[dict[str, Any]] | None = None
    if message.tool_calls:
        tool_calls_lc = [
            {
                "id": tc.id,
                "name": tc.name,
                "args": tc.arguments,
                "type": "tool_call",
            }
            for tc in message.tool_calls
        ]
    return AIMessage(content=message.content, tool_calls=tool_calls_lc or [])


def to_langchain_messages(messages: list[Message]) -> list[BaseMessage]:
    """Convert a list of domain messages to LangChain messages."""
    return [to_langchain_message(m) for m in messages]


def from_langchain_message(message: BaseMessage) -> Message:
    """Convert a LangChain BaseMessage to a domain Message."""
    if isinstance(message, SystemMessage):
        return Message(role=MessageRole.SYSTEM, content=str(message.content))
    if isinstance(message, HumanMessage):
        return Message(role=MessageRole.USER, content=str(message.content))
    if isinstance(message, ToolMessage):
        return Message(
            role=MessageRole.TOOL,
            content=str(message.content),
            tool_call_id=message.tool_call_id,
            name=message.name,
        )
    if isinstance(message, AIMessage):
        tool_calls: list[ToolCall] | None = None
        if message.tool_calls:
            tool_calls = []
            for tc in message.tool_calls:
                args = tc.get("args", {})
                if isinstance(args, str):
                    args = json.loads(args)
                tool_calls.append(
                    ToolCall(
                        id=tc.get("id", ""),
                        name=tc.get("name", ""),
                        arguments=args,
                    )
                )
        return Message(
            role=MessageRole.ASSISTANT,
            content=str(message.content),
            tool_calls=tool_calls,
        )
    return Message(role=MessageRole.ASSISTANT, content=str(message.content))


def from_langchain_messages(messages: list[BaseMessage]) -> list[Message]:
    """Convert LangChain messages to domain messages."""
    return [from_langchain_message(m) for m in messages]
