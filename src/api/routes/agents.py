"""Agent execution and task API routes."""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, status
from sse_starlette.sse import EventSourceResponse

from src.agents.events import AgentEvent
from src.api.deps import (
    AgentServiceDep,
    CurrentUserDep,
    PermissionCheckerDep,
    TaskServiceDep,
)
from src.api.schemas.agent import (
    AgentRunRequest,
    AgentRunResponse,
    TaskApprovalRequest,
    TaskResponse,
    TaskSubmitRequest,
)
from src.api.schemas.sse import SSEEvent

router = APIRouter(prefix="/agents", tags=["agents"])


async def _sse_generator(events: AsyncIterator[AgentEvent]) -> AsyncIterator[dict[str, str]]:
    event_counter = 0
    async for agent_event in events:
        event_counter += 1
        sse = SSEEvent.from_agent_event(agent_event, event_id=str(event_counter))
        yield {"event": sse.event, "data": sse.data, "id": sse.id or str(event_counter)}


@router.post("/run")
async def run_agent(
    request: AgentRunRequest,
    user: CurrentUserDep,
    agent_service: AgentServiceDep,
    permissions: PermissionCheckerDep,
):
    """Execute an agent run. Returns SSE stream by default."""
    permissions.require_permission(user, "agent:run")

    if request.stream:
        events = agent_service.stream(request, user.user_id, user.tenant_id)
        return EventSourceResponse(_sse_generator(events))

    result = await agent_service.run(request, user.user_id, user.tenant_id)
    return AgentRunResponse(
        run_id=result.run_id,
        session_id=result.session_id,
        answer=result.answer,
        iterations=result.iterations,
        token_usage=result.token_usage,
        duration_ms=result.duration_ms,
    )


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_task(
    request: TaskSubmitRequest,
    user: CurrentUserDep,
    task_service: TaskServiceDep,
    permissions: PermissionCheckerDep,
) -> TaskResponse:
    """Submit an async agent task for background execution."""
    permissions.require_permission(user, "agent:run")
    return await task_service.submit(request, user.user_id, user.tenant_id)


@router.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: UUID,
    user: CurrentUserDep,
    task_service: TaskServiceDep,
    permissions: PermissionCheckerDep,
) -> TaskResponse:
    """Get the current status of a background task."""
    permissions.require_permission(user, "agent:run")
    return await task_service.get_status(task_id, user.tenant_id)


@router.post("/tasks/{task_id}/approve", response_model=TaskResponse)
async def approve_task(
    task_id: UUID,
    request: TaskApprovalRequest,
    user: CurrentUserDep,
    task_service: TaskServiceDep,
    permissions: PermissionCheckerDep,
) -> TaskResponse:
    """Process a human approval decision for a waiting task."""
    permissions.require_permission(user, "agent:run")
    return await task_service.approve(task_id, request, user.tenant_id)


@router.post("/tasks/{task_id}/cancel", response_model=TaskResponse)
async def cancel_task(
    task_id: UUID,
    user: CurrentUserDep,
    task_service: TaskServiceDep,
    permissions: PermissionCheckerDep,
) -> TaskResponse:
    """Cancel a pending or running task."""
    permissions.require_permission(user, "agent:run")
    return await task_service.cancel(task_id, user.tenant_id)


@router.post("/tasks/{task_id}/resume", response_model=TaskResponse)
async def resume_task(
    task_id: UUID,
    user: CurrentUserDep,
    task_service: TaskServiceDep,
    permissions: PermissionCheckerDep,
) -> TaskResponse:
    """Resume a paused task from checkpoint."""
    permissions.require_permission(user, "agent:run")
    return await task_service.resume(task_id, user.tenant_id)
