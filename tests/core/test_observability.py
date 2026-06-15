"""Tests for health checker, metrics, and logging."""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.health import PlatformHealthChecker
from src.core.logging import StructlogLoggerFactory, setup_logging
from src.core.metrics import PrometheusMeter
from src.core.observability import HealthStatus


@pytest.mark.asyncio
async def test_liveness_always_healthy() -> None:
    """Liveness probe should always return healthy."""
    checker = PlatformHealthChecker()
    result = await checker.check_liveness()
    assert result.status == HealthStatus.HEALTHY


@pytest.mark.asyncio
async def test_readiness_with_healthy_deps() -> None:
    """Readiness should be healthy when DB and Redis respond."""
    session = AsyncMock()
    session.execute = AsyncMock()

    @asynccontextmanager
    async def _session():
        yield session

    db_factory = MagicMock()
    db_factory.session = _session

    redis = AsyncMock()
    redis.ping = AsyncMock(return_value=True)

    checker = PlatformHealthChecker(db_factory=db_factory, redis=redis)
    result = await checker.check_readiness()
    assert result.status == HealthStatus.HEALTHY
    assert len(result.components) == 2


@pytest.mark.asyncio
async def test_readiness_unhealthy_redis() -> None:
    """Readiness should be unhealthy when Redis fails."""
    redis = AsyncMock()
    redis.ping = AsyncMock(side_effect=ConnectionError("redis down"))

    checker = PlatformHealthChecker(redis=redis)
    result = await checker.check_readiness()
    assert result.status == HealthStatus.UNHEALTHY


def test_prometheus_meter_counters() -> None:
    """Metrics should increment counters without error."""
    meter = PrometheusMeter()
    meter.increment_counter("test_counter", labels={"status": "ok"})
    meter.observe_histogram("test_histogram", 0.5, labels={"op": "test"})
    meter.set_gauge("test_gauge", 42.0)


def test_setup_logging() -> None:
    """Logging setup should not raise."""
    setup_logging(log_level="DEBUG", json_output=True)
    factory = StructlogLoggerFactory()
    logger = factory.get_logger("test")
    logger.info("test_event", key="value")
