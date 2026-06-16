"""Tests for agent message converters."""

from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from src.agents.messages import from_langchain_message, to_langchain_message
from src.llm.models import Message, MessageRole, ToolCall


def test_roundtrip_user_message() -> None:
    """User messages should roundtrip through LangChain."""
    original = Message(role=MessageRole.USER, content="hello")
    lc = to_langchain_message(original)
    assert isinstance(lc, HumanMessage)
    restored = from_langchain_message(lc)
    assert restored.role == MessageRole.USER
    assert restored.content == "hello"


def test_roundtrip_assistant_with_tool_calls() -> None:
    """Assistant messages with tool calls should roundtrip."""
    original = Message(
        role=MessageRole.ASSISTANT,
        content="",
        tool_calls=[ToolCall(id="c1", name="calculator", arguments={"expression": "1+1"})],
    )
    lc = to_langchain_message(original)
    assert isinstance(lc, AIMessage)
    restored = from_langchain_message(lc)
    assert restored.tool_calls is not None
    assert restored.tool_calls[0].name == "calculator"


def test_tool_message_roundtrip() -> None:
    """Tool messages should roundtrip."""
    lc = ToolMessage(content="result", tool_call_id="c1", name="calculator")
    restored = from_langchain_message(lc)
    assert restored.role == MessageRole.TOOL
    assert restored.tool_call_id == "c1"
