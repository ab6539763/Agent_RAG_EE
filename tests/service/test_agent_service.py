"""Tests for agent service implementation."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from src.agents.events import AgentEvent, AgentEventType
from src.agents.state import AgentRunResult
from src.api.schemas.agent import AgentRunRequest
from src.core.prompt_guard import DefaultPromptGuard
from src.llm.models import Message, MessageRole, TokenUsage
from src.service.agent_service_impl import DefaultAgentService


@pytest.fixture
def agent_service() -> DefaultAgentService:
    graph = AsyncMock()
    run_id = uuid4()

    async def astream(_config, _message):
        yield AgentEvent.run_started(run_id, "react")
        yield AgentEvent.token(run_id, "answer")
        yield AgentEvent.run_completed(run_id, TokenUsage(), 1.0)

    graph.astream = astream
    graph.arun = AsyncMock(
        return_value=AgentRunResult(
            run_id=run_id,
            session_id="sess_1",
            answer="answer",
            messages=[],
            tool_results=[],
            iterations=1,
        ),
    )

    factory = MagicMock()
    factory.get_graph = MagicMock(return_value=graph)

    memory = AsyncMock()
    memory.load_context = AsyncMock()
    memory.save_turn = AsyncMock()

    return DefaultAgentService(
        settings=MagicMock(llm_default_model="test-model", agent_max_iterations=5),
        graph_factory=factory,
        memory_manager=memory,
        prompt_guard=DefaultPromptGuard(),
        meter=MagicMock(),
    )


@pytest.mark.asyncio
async def test_build_run_config_generates_session(agent_service: DefaultAgentService) -> None:
    request = AgentRunRequest(message="hi")
    config = agent_service.build_run_config(request, "user-1", "tenant-1")
    assert config.session_id.startswith("sess_")
    assert config.tenant_id == "tenant-1"


@pytest.mark.asyncio
async def test_run_persists_turn(agent_service: DefaultAgentService) -> None:
    request = AgentRunRequest(message="hello", session_id="sess_fixed", stream=False)
    result = await agent_service.run(request, "user-1", "tenant-1")
    assert result.answer == "answer"
    agent_service._memory_manager.save_turn.assert_awaited_once()


@pytest.mark.asyncio
async def test_stream_yields_events(agent_service: DefaultAgentService) -> None:
    request = AgentRunRequest(message="hello", session_id="sess_fixed")
    events = []
    async for event in agent_service.stream(request, "user-1", "tenant-1"):
        events.append(event.event_type)
    assert AgentEventType.RUN_STARTED in events
    assert AgentEventType.TOKEN in events
