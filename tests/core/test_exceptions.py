"""Tests for exception hierarchy."""

from __future__ import annotations

from src.core.exceptions import (
    AgentPlatformError,
    AuthenticationError,
    CircuitBreakerOpenError,
    ErrorCode,
    LLMRateLimitError,
    ToolNotFoundError,
)


def test_error_to_dict() -> None:
    """Errors should serialize to API-friendly dicts."""
    error = AgentPlatformError("something failed", details={"key": "value"})
    data = error.to_dict()
    assert data["code"] == ErrorCode.INTERNAL_ERROR.value
    assert data["message"] == "something failed"
    assert data["details"]["key"] == "value"


def test_subclass_status_codes() -> None:
    """Subclasses should have correct HTTP status codes."""
    assert AuthenticationError("x").status_code == 401
    assert LLMRateLimitError("x").status_code == 429
    assert CircuitBreakerOpenError("x").status_code == 503
    assert ToolNotFoundError("x").status_code == 404
