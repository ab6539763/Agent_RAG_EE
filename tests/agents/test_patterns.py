"""Tests for Planner-Executor and Multi-Agent graphs."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from src.agents.graph import AgentType
from src.llm.models import CompletionResponse, Message, MessageRole, TokenUsage


@pytest.mark.asyncio
async def test_planner_executor_arun(agent_factory, run_config, mock_llm) -> None:
    """Planner-Executor should plan, execute, and synthesize."""
    mock_llm.acomplete = AsyncMock(
        side_effect=[
            CompletionResponse(
                message=Message(
                    role=MessageRole.ASSISTANT,
                    content='[{"step_id": 1, "description": "Calculate", "tool_name": "calculator", "tool_args": {"expression": "3*3"}}]',
                ),
                model="openai/gpt-4o-mini",
                usage=TokenUsage(input_tokens=10, output_tokens=20, total_tokens=30),
            ),
            CompletionResponse(
                message=Message(role=MessageRole.ASSISTANT, content="The result is 9."),
                model="openai/gpt-4o-mini",
                usage=TokenUsage(input_tokens=15, output_tokens=10, total_tokens=25),
            ),
        ],
    )
    run_config.agent_type = "planner_executor"
    graph = agent_factory.get_graph(AgentType.PLANNER_EXECUTOR)
    result = await graph.arun(run_config, "What is 3*3?")
    assert "9" in result.answer
    assert len(result.tool_results) >= 1


@pytest.mark.asyncio
async def test_multi_agent_arun(agent_factory, run_config, mock_llm) -> None:
    """Multi-agent should delegate and aggregate."""
    mock_llm.acomplete = AsyncMock(
        side_effect=[
            CompletionResponse(
                message=Message(
                    role=MessageRole.ASSISTANT,
                    content='{"agent": "researcher", "instruction": "Research AI trends"}',
                ),
                model="openai/gpt-4o-mini",
                usage=TokenUsage(input_tokens=10, output_tokens=10, total_tokens=20),
            ),
            CompletionResponse(
                message=Message(role=MessageRole.ASSISTANT, content="AI is growing rapidly."),
                model="openai/gpt-4o-mini",
                usage=TokenUsage(input_tokens=10, output_tokens=15, total_tokens=25),
            ),
            CompletionResponse(
                message=Message(
                    role=MessageRole.ASSISTANT,
                    content='{"agent": "done", "instruction": ""}',
                ),
                model="openai/gpt-4o-mini",
                usage=TokenUsage(input_tokens=10, output_tokens=5, total_tokens=15),
            ),
        ],
    )
    run_config.agent_type = "multi_agent"
    graph = agent_factory.get_graph(AgentType.MULTI_AGENT)
    result = await graph.arun(run_config, "Tell me about AI")
    assert result.answer
    assert "researcher" in result.answer.lower() or "growing" in result.answer.lower()


@pytest.mark.asyncio
async def test_factory_returns_all_types(agent_factory) -> None:
    """Factory should provide all three agent types."""
    for agent_type in AgentType:
        graph = agent_factory.get_graph(agent_type)
        assert graph.agent_type == agent_type
