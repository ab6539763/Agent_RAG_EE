"""Tests for ReAct agent graph."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from src.agents.graph import AgentType
from src.agents.state import AgentRunConfig
from src.llm.models import CompletionResponse, Message, MessageRole, TokenUsage, ToolCall


@pytest.mark.asyncio
async def test_react_arun_simple(agent_factory, run_config, mock_llm) -> None:
    """ReAct agent should return a final answer."""
    graph = agent_factory.get_graph(AgentType.REACT)
    result = await graph.arun(run_config, "What is 2+2?")
    assert result.answer == "The answer is 42."
    assert result.iterations >= 1
    mock_llm.acomplete.assert_awaited()


@pytest.mark.asyncio
async def test_react_with_tool_call(agent_factory, run_config, mock_llm) -> None:
    """ReAct agent should execute tools when LLM requests them."""
    mock_llm.acomplete = AsyncMock(
        side_effect=[
            CompletionResponse(
                message=Message(
                    role=MessageRole.ASSISTANT,
                    content="",
                    tool_calls=[
                        ToolCall(id="call_1", name="calculator", arguments={"expression": "2+2"}),
                    ],
                ),
                model="openai/gpt-4o-mini",
                usage=TokenUsage(input_tokens=10, output_tokens=5, total_tokens=15),
                finish_reason="tool_calls",
            ),
            CompletionResponse(
                message=Message(role=MessageRole.ASSISTANT, content="2+2 equals 4."),
                model="openai/gpt-4o-mini",
                usage=TokenUsage(input_tokens=20, output_tokens=8, total_tokens=28),
                finish_reason="stop",
            ),
        ],
    )
    graph = agent_factory.get_graph(AgentType.REACT)
    result = await graph.arun(run_config, "Calculate 2+2")
    assert "4" in result.answer
    assert len(result.tool_results) == 1
    assert result.tool_results[0].tool_name == "calculator"


@pytest.mark.asyncio
async def test_react_astream(agent_factory, run_config) -> None:
    """ReAct agent stream should emit events."""
    graph = agent_factory.get_graph(AgentType.REACT)
    events = [e async for e in graph.astream(run_config, "Hello")]
    event_types = {e.event_type.value for e in events}
    assert "run_started" in event_types
    assert "run_completed" in event_types
