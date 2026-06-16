"""Shared test fixtures for agents and tools."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from src.agents.factory import DefaultAgentGraphFactory
from src.agents.graph import AgentType
from src.agents.state import AgentRunConfig
from src.core.auth import DefaultPermissionChecker
from src.llm.models import CompletionResponse, Message, MessageRole, TokenUsage
from src.tools import DefaultToolRegistry, register_builtin_tools


@pytest.fixture
def tool_registry() -> DefaultToolRegistry:
    """Tool registry with built-in tools registered."""
    registry = DefaultToolRegistry(DefaultPermissionChecker())
    register_builtin_tools(registry)
    return registry


@pytest.fixture
def mock_llm() -> AsyncMock:
    """Mock LLM that returns a simple assistant response."""
    llm = AsyncMock()
    llm.default_model = "openai/gpt-4o-mini"
    llm.embedding_model = "openai/text-embedding-3-small"
    llm.acomplete = AsyncMock(
        return_value=CompletionResponse(
            message=Message(role=MessageRole.ASSISTANT, content="The answer is 42."),
            model="openai/gpt-4o-mini",
            usage=TokenUsage(input_tokens=10, output_tokens=5, total_tokens=15),
            finish_reason="stop",
        ),
    )
    return llm


@pytest.fixture
def agent_factory(mock_llm: AsyncMock, tool_registry: DefaultToolRegistry) -> DefaultAgentGraphFactory:
    """Agent graph factory with mocked LLM."""
    return DefaultAgentGraphFactory(mock_llm, tool_registry)


@pytest.fixture
def run_config() -> AgentRunConfig:
    """Standard agent run configuration for tests."""
    return AgentRunConfig(
        agent_type="react",
        session_id="session-1",
        tenant_id="tenant-1",
        user_id="user-1",
        max_iterations=5,
    )
