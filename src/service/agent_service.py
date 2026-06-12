"""Agent service interface for orchestrating agent execution."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from uuid import UUID

from src.agents.events import AgentEvent
from src.agents.state import AgentRunConfig, AgentRunResult
from src.api.schemas.agent import AgentRunRequest


class AgentService(ABC):
    """Orchestrates agent execution across memory, tools, and LLM.

    Responsibilities:
    - Load conversation context from memory
    - Select and configure the appropriate agent graph
    - Stream execution events for SSE
    - Persist conversation turns after completion
  - Apply prompt injection guards on user input
    """

    @abstractmethod
    async def run(self, request: AgentRunRequest, user_id: str, tenant_id: str) -> AgentRunResult:
        """Execute an agent run to completion (non-streaming)."""
        ...

    @abstractmethod
    async def stream(
        self,
        request: AgentRunRequest,
        user_id: str,
        tenant_id: str,
    ) -> AsyncIterator[AgentEvent]:
        """Execute an agent run with streaming events for SSE."""
        ...

    @abstractmethod
    async def resume(
        self,
        run_id: UUID,
        *,
        approved: bool | None = None,
    ) -> AsyncIterator[AgentEvent]:
        """Resume a paused or approval-waiting agent run."""
        ...

    @abstractmethod
    def build_run_config(
        self,
        request: AgentRunRequest,
        user_id: str,
        tenant_id: str,
    ) -> AgentRunConfig:
        """Build agent run configuration from API request."""
        ...
