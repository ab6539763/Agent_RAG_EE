"""Observability interfaces: tracing, metrics, and health checks."""

from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field


class HealthStatus(StrEnum):
    """Health check result status."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


class ComponentHealth(BaseModel):
    """Health status of a single infrastructure component."""

    name: str
    status: HealthStatus
    latency_ms: float | None = None
    message: str | None = None


class HealthCheckResult(BaseModel):
    """Aggregated health check response."""

    status: HealthStatus
    version: str
    components: list[ComponentHealth] = Field(default_factory=list)


@runtime_checkable
class Tracer(Protocol):
    """Protocol for distributed tracing (OpenTelemetry wrapper)."""

    def start_span(
        self,
        name: str,
        *,
        attributes: dict[str, Any] | None = None,
    ) -> AbstractAsyncContextManager[Any]:
        """Create a tracing span as an async context manager."""
        ...

    def inject_context(self, carrier: dict[str, str]) -> None:
        """Inject trace context into HTTP headers for propagation."""
        ...


@runtime_checkable
class Meter(Protocol):
    """Protocol for application metrics (Prometheus wrapper)."""

    def increment_counter(
        self,
        name: str,
        *,
        value: float = 1.0,
        labels: dict[str, str] | None = None,
    ) -> None:
        """Increment a counter metric."""
        ...

    def observe_histogram(
        self,
        name: str,
        value: float,
        *,
        labels: dict[str, str] | None = None,
    ) -> None:
        """Record a histogram observation."""
        ...

    def set_gauge(
        self,
        name: str,
        value: float,
        *,
        labels: dict[str, str] | None = None,
    ) -> None:
        """Set a gauge metric value."""
        ...


class HealthChecker(ABC):
    """Abstract base for infrastructure health checks."""

    @abstractmethod
    async def check_liveness(self) -> HealthCheckResult:
        """Basic liveness probe — is the process alive?"""
        ...

    @abstractmethod
    async def check_readiness(self) -> HealthCheckResult:
        """Readiness probe — are all dependencies reachable?"""
        ...
