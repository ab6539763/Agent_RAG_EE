"""Default agent service implementation."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

from src.agents.events import AgentEvent, AgentEventType
from src.agents.graph import AgentType
from src.agents.state import AgentRunConfig, AgentRunResult
from src.api.schemas.agent import AgentRunRequest
from src.core.config import Settings
from src.core.exceptions import AgentError, ValidationError
from src.core.metrics import PrometheusMeter
from src.core.prompt_guard import DefaultPromptGuard
from src.llm.models import Message, MessageRole
from src.memory.manager import MemoryManager
from src.memory.models import ConversationTurn
from src.service.agent_service import AgentService
from src.agents.graph import AgentGraphFactory


class DefaultAgentService(AgentService):
    """Orchestrates agent runs with memory, prompt guard, and observability."""

    def __init__(
        self,
        *,
        settings: Settings,
        graph_factory: AgentGraphFactory,
        memory_manager: MemoryManager,
        prompt_guard: DefaultPromptGuard,
        meter: PrometheusMeter,
    ) -> None:
        self._settings = settings
        self._graph_factory = graph_factory
        self._memory_manager = memory_manager
        self._prompt_guard = prompt_guard
        self._meter = meter

    def build_run_config(
        self,
        request: AgentRunRequest,
        user_id: str,
        tenant_id: str,
    ) -> AgentRunConfig:
        """Build agent run configuration from API request."""
        session_id = request.session_id or f"sess_{uuid4().hex[:12]}"
        return AgentRunConfig(
            agent_type=request.agent_type,
            session_id=session_id,
            tenant_id=tenant_id,
            user_id=user_id,
            model=request.model or self._settings.llm_default_model,
            max_iterations=self._settings.agent_max_iterations,
            tools=request.tools,
            system_prompt=request.system_prompt,
            metadata=request.metadata,
        )

    async def run(
        self,
        request: AgentRunRequest,
        user_id: str,
        tenant_id: str,
    ) -> AgentRunResult:
        """Execute an agent run to completion (non-streaming)."""
        config = self.build_run_config(request, user_id, tenant_id)
        message = self._validate_and_wrap_message(request.message)
        graph = self._graph_factory.get_graph(AgentType(config.agent_type))

        start = time.perf_counter()
        await self._memory_manager.load_context(
            config.session_id,
            tenant_id,
            query=request.message,
        )
        result = await graph.arun(config, message)
        await self._persist_turn(config, tenant_id, request.message, result)
        duration_ms = (time.perf_counter() - start) * 1000
        self._record_metrics(config.agent_type, "success", duration_ms)
        return result

    async def stream(
        self,
        request: AgentRunRequest,
        user_id: str,
        tenant_id: str,
    ) -> AsyncIterator[AgentEvent]:
        """Execute an agent run with streaming events for SSE."""
        config = self.build_run_config(request, user_id, tenant_id)
        message = self._validate_and_wrap_message(request.message)
        graph = self._graph_factory.get_graph(AgentType(config.agent_type))

        start = time.perf_counter()
        await self._memory_manager.load_context(
            config.session_id,
            tenant_id,
            query=request.message,
        )

        final_answer = ""
        token_usage: dict[str, int] = {}
        status = "success"

        try:
            async for event in graph.astream(config, message):
                if event.event_type == AgentEventType.TOKEN:
                    final_answer = str(event.data.get("content", final_answer))
                elif event.event_type == AgentEventType.RUN_COMPLETED:
                    usage = event.data.get("usage", {})
                    if isinstance(usage, dict):
                        token_usage = {
                            "input_tokens": int(usage.get("input_tokens", 0)),
                            "output_tokens": int(usage.get("output_tokens", 0)),
                            "total_tokens": int(usage.get("total_tokens", 0)),
                        }
                elif event.event_type == AgentEventType.ERROR:
                    status = "error"
                yield event
        except Exception as exc:
            status = "error"
            run_id = uuid4()
            yield AgentEvent.error(run_id, "AGENT_EXECUTION_ERROR", str(exc))
            raise AgentError(str(exc)) from exc
        finally:
            if final_answer:
                result = AgentRunResult(
                    run_id=uuid4(),
                    session_id=config.session_id,
                    answer=final_answer,
                    messages=[],
                    tool_results=[],
                    iterations=0,
                    token_usage=token_usage,
                    duration_ms=(time.perf_counter() - start) * 1000,
                )
                await self._persist_turn(config, tenant_id, request.message, result)
            duration_ms = (time.perf_counter() - start) * 1000
            self._record_metrics(config.agent_type, status, duration_ms)

    async def resume(
        self,
        run_id: UUID,
        *,
        approved: bool | None = None,
    ) -> AsyncIterator[AgentEvent]:
        """Resume a paused or approval-waiting agent run."""
        graph = self._graph_factory.get_graph(AgentType.REACT)
        async for event in graph.resume(run_id, approval=approved):
            yield event

    def _validate_and_wrap_message(self, message: str) -> str:
        guard_result = self._prompt_guard.check(message)
        if not guard_result.is_safe:
            raise ValidationError(
                "User message failed prompt safety check",
                details={
                    "risk_score": guard_result.risk_score,
                    "patterns": guard_result.detected_patterns,
                },
            )
        return self._prompt_guard.wrap_user_input(message)

    async def _persist_turn(
        self,
        config: AgentRunConfig,
        tenant_id: str,
        user_message: str,
        result: AgentRunResult,
    ) -> None:
        turn = ConversationTurn(
            turn_id=uuid4(),
            session_id=config.session_id,
            tenant_id=tenant_id,
            user_message=Message(role=MessageRole.USER, content=user_message),
            assistant_message=Message(role=MessageRole.ASSISTANT, content=result.answer),
            token_usage=result.token_usage,
        )
        await self._memory_manager.save_turn(turn)

    def _record_metrics(self, agent_type: str, status: str, duration_ms: float) -> None:
        self._meter.increment_counter(
            "agent_run_total",
            labels={"agent_type": agent_type, "status": status},
        )
        self._meter.observe_histogram(
            "agent_run_duration_seconds",
            duration_ms / 1000.0,
            labels={"agent_type": agent_type},
        )
