"""OpenTelemetry tracing wrapper."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from src.core.config import Settings


class OpenTelemetryTracer:
    """OpenTelemetry tracer with async span context manager."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._provider = TracerProvider(
            resource=Resource.create({"service.name": settings.otel_service_name}),
        )
        trace.set_tracer_provider(self._provider)
        self._tracer = trace.get_tracer(settings.otel_service_name)
        self._propagator = TraceContextTextMapPropagator()

        if settings.otel_enabled:
            self._setup_exporter(settings.otel_exporter_endpoint)

    def _setup_exporter(self, endpoint: str) -> None:
        """Configure OTLP exporter when telemetry is enabled."""
        try:
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

            exporter = OTLPSpanExporter(endpoint=endpoint, insecure=True)
            self._provider.add_span_processor(BatchSpanProcessor(exporter))
        except ImportError:
            pass

    @asynccontextmanager
    async def start_span(
        self,
        name: str,
        *,
        attributes: dict[str, Any] | None = None,
    ) -> Any:
        """Create an async tracing span."""
        with self._tracer.start_as_current_span(name) as span:
            if attributes:
                for key, value in attributes.items():
                    span.set_attribute(key, value)
            try:
                yield span
            except Exception as exc:
                span.set_status(StatusCode.ERROR, str(exc))
                span.record_exception(exc)
                raise

    def inject_context(self, carrier: dict[str, str]) -> None:
        """Inject trace context into a header carrier dict."""
        self._propagator.inject(carrier)
