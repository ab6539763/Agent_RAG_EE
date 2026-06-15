"""Platform health check implementation."""

from __future__ import annotations

import time

from typing import TYPE_CHECKING

from sqlalchemy import text

from src import __version__
from src.core.observability import (
    ComponentHealth,
    HealthCheckResult,
    HealthChecker,
    HealthStatus,
)

if TYPE_CHECKING:
    from src.infrastructure.database import DatabaseSessionFactory
    from src.infrastructure.redis_client import RedisClient


class PlatformHealthChecker(HealthChecker):
    """Health checker that probes database and Redis connectivity."""

    def __init__(
        self,
        *,
        db_factory: DatabaseSessionFactory | None = None,
        redis: RedisClient | None = None,
    ) -> None:
        self._db_factory = db_factory
        self._redis = redis

    async def check_liveness(self) -> HealthCheckResult:
        """Return healthy if the process is running."""
        return HealthCheckResult(
            status=HealthStatus.HEALTHY,
            version=__version__,
            components=[
                ComponentHealth(name="process", status=HealthStatus.HEALTHY),
            ],
        )

    async def check_readiness(self) -> HealthCheckResult:
        """Probe database and Redis and aggregate status."""
        components: list[ComponentHealth] = []
        overall = HealthStatus.HEALTHY

        if self._db_factory is not None:
            db_health = await self._check_database()
            components.append(db_health)
            if db_health.status == HealthStatus.UNHEALTHY:
                overall = HealthStatus.UNHEALTHY
            elif db_health.status == HealthStatus.DEGRADED and overall == HealthStatus.HEALTHY:
                overall = HealthStatus.DEGRADED

        if self._redis is not None:
            redis_health = await self._check_redis()
            components.append(redis_health)
            if redis_health.status == HealthStatus.UNHEALTHY:
                overall = HealthStatus.UNHEALTHY
            elif redis_health.status == HealthStatus.DEGRADED and overall == HealthStatus.HEALTHY:
                overall = HealthStatus.DEGRADED

        if not components:
            components.append(ComponentHealth(name="process", status=HealthStatus.HEALTHY))

        return HealthCheckResult(
            status=overall,
            version=__version__,
            components=components,
        )

    async def _check_database(self) -> ComponentHealth:
        start = time.perf_counter()
        try:
            async with self._db_factory.session() as session:  # type: ignore[union-attr]
                await session.execute(text("SELECT 1"))
            latency = (time.perf_counter() - start) * 1000
            return ComponentHealth(
                name="postgresql",
                status=HealthStatus.HEALTHY,
                latency_ms=latency,
            )
        except Exception as exc:
            latency = (time.perf_counter() - start) * 1000
            return ComponentHealth(
                name="postgresql",
                status=HealthStatus.UNHEALTHY,
                latency_ms=latency,
                message=str(exc),
            )

    async def _check_redis(self) -> ComponentHealth:
        start = time.perf_counter()
        try:
            ok = await self._redis.ping()  # type: ignore[union-attr]
            latency = (time.perf_counter() - start) * 1000
            status = HealthStatus.HEALTHY if ok else HealthStatus.UNHEALTHY
            return ComponentHealth(name="redis", status=status, latency_ms=latency)
        except Exception as exc:
            latency = (time.perf_counter() - start) * 1000
            return ComponentHealth(
                name="redis",
                status=HealthStatus.UNHEALTHY,
                latency_ms=latency,
                message=str(exc),
            )
