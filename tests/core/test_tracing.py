"""Tests for OpenTelemetry tracing wrapper."""

from __future__ import annotations

import pytest

from src.core.config import Settings
from src.core.tracing import OpenTelemetryTracer


@pytest.mark.asyncio
async def test_tracer_span_context() -> None:
    """Tracer should create spans without error when OTEL is disabled."""
    settings = Settings(secret_key="test-secret-key-for-unit-tests-32chars")
    tracer = OpenTelemetryTracer(settings)

    async with tracer.start_span("test.operation", attributes={"key": "value"}) as span:
        assert span is not None

    carrier: dict[str, str] = {}
    tracer.inject_context(carrier)
