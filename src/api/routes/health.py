"""Health and readiness API routes."""

from __future__ import annotations

from fastapi import APIRouter, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from src.api.deps import HealthCheckerDep, SettingsDep
from src.api.schemas.common import HealthResponse
from src.core.observability import HealthStatus

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(health_checker: HealthCheckerDep) -> HealthResponse:
    """Liveness probe — process is running."""
    result = await health_checker.check_liveness()
    return HealthResponse.from_health_check(result)


@router.get("/ready", response_model=HealthResponse)
async def ready(health_checker: HealthCheckerDep, response: Response) -> HealthResponse:
    """Readiness probe — dependencies are reachable."""
    result = await health_checker.check_readiness()
    if result.status == HealthStatus.UNHEALTHY:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse.from_health_check(result)


@router.get("/metrics")
async def metrics(settings: SettingsDep) -> Response:
    """Prometheus metrics endpoint."""
    if not settings.prometheus_enabled:
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
