"""Platform console API routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from src.api.deps import (
    ContainerDep,
    CurrentUserDep,
    PermissionCheckerDep,
    TaskServiceDep,
)
from src.platform.models import LoadTestRequest, TestRunRequest
from src.platform.service import PlatformConsoleService

router = APIRouter(prefix="/platform", tags=["platform"])


def _platform_service(container: ContainerDep) -> PlatformConsoleService:
    svc: PlatformConsoleService | None = getattr(container, "platform_service", None)
    if svc is None:
        msg = "Platform console service is not initialized"
        raise RuntimeError(msg)
    return svc


@router.get("/overview")
async def overview(
    container: ContainerDep,
    user: CurrentUserDep,
    permissions: PermissionCheckerDep,
):
    """Dashboard overview with health and feature list."""
    permissions.require_permission(user, "platform:access")
    return await _platform_service(container).get_overview()


@router.get("/settings")
async def settings_summary(
    container: ContainerDep,
    user: CurrentUserDep,
    permissions: PermissionCheckerDep,
):
    """Redacted settings summary."""
    permissions.require_permission(user, "platform:access")
    return _platform_service(container).get_settings_summary()


@router.get("/endpoints")
async def list_endpoints(
    request: Request,
    container: ContainerDep,
    user: CurrentUserDep,
    permissions: PermissionCheckerDep,
):
    """List all OpenAPI endpoints for API explorer."""
    permissions.require_permission(user, "platform:access")
    schema = request.app.openapi()
    return _platform_service(container).list_openapi_endpoints(schema)


@router.post("/tests/run")
async def run_tests(
    body: TestRunRequest,
    container: ContainerDep,
    user: CurrentUserDep,
    permissions: PermissionCheckerDep,
):
    """Start pytest run in background."""
    permissions.require_permission(user, "platform:access")
    return await _platform_service(container).run_tests(body)


@router.get("/tests")
async def list_tests(
    container: ContainerDep,
    user: CurrentUserDep,
    permissions: PermissionCheckerDep,
):
    """List recent test runs."""
    permissions.require_permission(user, "platform:access")
    return _platform_service(container).list_test_runs()


@router.get("/tests/{run_id}")
async def get_test(
    run_id: UUID,
    container: ContainerDep,
    user: CurrentUserDep,
    permissions: PermissionCheckerDep,
):
    """Get test run by ID."""
    permissions.require_permission(user, "platform:access")
    result = await _platform_service(container).get_test_run(run_id)
    if result is None:
        from src.core.exceptions import NotFoundError

        raise NotFoundError(f"Test run {run_id} not found")
    return result


@router.post("/loadtest/run")
async def run_load_test(
    body: LoadTestRequest,
    container: ContainerDep,
    user: CurrentUserDep,
    permissions: PermissionCheckerDep,
):
    """Start HTTP load test in background."""
    permissions.require_permission(user, "platform:access")
    return await _platform_service(container).run_load_test(body)


@router.get("/loadtest")
async def list_load_tests(
    container: ContainerDep,
    user: CurrentUserDep,
    permissions: PermissionCheckerDep,
):
    """List recent load test runs."""
    permissions.require_permission(user, "platform:access")
    return _platform_service(container).list_load_tests()


@router.get("/loadtest/{run_id}")
async def get_load_test(
    run_id: UUID,
    container: ContainerDep,
    user: CurrentUserDep,
    permissions: PermissionCheckerDep,
):
    """Get load test run by ID."""
    permissions.require_permission(user, "platform:access")
    result = await _platform_service(container).get_load_test(run_id)
    if result is None:
        from src.core.exceptions import NotFoundError

        raise NotFoundError(f"Load test {run_id} not found")
    return result


@router.get("/metrics/summary")
async def metrics_summary(
    container: ContainerDep,
    user: CurrentUserDep,
    permissions: PermissionCheckerDep,
):
    """Parse Prometheus metrics into dashboard summary."""
    permissions.require_permission(user, "platform:access")
    import httpx

    port = container.settings.api_port
    async with httpx.AsyncClient() as client:
        response = await client.get(f"http://127.0.0.1:{port}/metrics", timeout=10.0)
        text = response.text if response.status_code == 200 else ""
    return await _platform_service(container).get_metrics_summary(text)


@router.get("/tasks/recent")
async def recent_tasks(
    task_service: TaskServiceDep,
    user: CurrentUserDep,
    permissions: PermissionCheckerDep,
    limit: int = 20,
):
    """Placeholder for recent tasks — returns empty until task listing is added."""
    permissions.require_permission(user, "platform:access")
    _ = task_service
    return {"items": [], "total": 0, "limit": limit}


@router.get("/console", response_class=HTMLResponse, include_in_schema=False)
async def console_redirect():
    """Redirect hint for console UI."""
    return HTMLResponse(
        '<html><head><meta http-equiv="refresh" content="0;url=/console/"></head>'
        "<body>Redirecting to <a href='/console/'>Platform Console</a></body></html>",
    )
