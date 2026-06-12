"""Common API schemas shared across endpoints."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

from src.core.observability import HealthCheckResult

T = TypeVar("T")


class ErrorResponse(BaseModel):
    """Standard error response body."""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    """Health check endpoint response."""

    status: str
    version: str
    components: list[dict[str, Any]] = Field(default_factory=list)

    @classmethod
    def from_health_check(cls, result: HealthCheckResult) -> HealthResponse:
        """Convert a HealthCheckResult to API response."""
        return cls(
            status=result.status.value,
            version=result.version,
            components=[c.model_dump() for c in result.components],
        )


class PaginatedResponse(BaseModel, Generic[T]):
    """Generic paginated list response."""

    items: list[T]
    total: int
    offset: int
    limit: int
