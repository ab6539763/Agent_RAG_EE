"""Platform console API models."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class JobStatus(StrEnum):
    """Status for async platform jobs (tests, load tests)."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ComponentOverview(BaseModel):
    """Single infrastructure component summary."""

    name: str
    status: str
    latency_ms: float | None = None
    message: str | None = None


class PlatformOverview(BaseModel):
    """Dashboard overview snapshot."""

    version: str
    app_env: str
    health_status: str
    ready_status: str
    components: list[ComponentOverview] = Field(default_factory=list)
    api_prefix: str
    allowed_features: list[str] = Field(default_factory=list)
    uptime_hint: str = "Process running"


class TestRunRequest(BaseModel):
    """Request to execute pytest."""

    paths: list[str] = Field(default_factory=lambda: ["tests"])
    markers: str | None = None
    coverage: bool = True
    extra_args: list[str] = Field(default_factory=list)


class TestRunResult(BaseModel):
    """Pytest execution result."""

    id: UUID
    status: JobStatus
    exit_code: int | None = None
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    duration_seconds: float = 0.0
    coverage_percent: float | None = None
    output: str = ""
    created_at: datetime
    completed_at: datetime | None = None


class LoadTestRequest(BaseModel):
    """Load test configuration."""

    base_url: str | None = Field(
        default=None,
        description="Target base URL; defaults to local API",
    )
    concurrency: int = Field(default=50, ge=1, le=500)
    requests: int = Field(default=2000, ge=10, le=100_000)
    api_key: str | None = None


class LoadTestEndpointSummary(BaseModel):
    """Per-endpoint load test stats."""

    name: str
    total: int
    success: int
    failures: int
    success_rate: float
    latency_avg_ms: float
    latency_p95_ms: float
    latency_p99_ms: float


class LoadTestResult(BaseModel):
    """Load test execution result."""

    id: UUID
    status: JobStatus
    report: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    completed_at: datetime | None = None


class MetricsSummary(BaseModel):
    """Parsed Prometheus metrics highlights."""

    counters: dict[str, float] = Field(default_factory=dict)
    histograms: dict[str, dict[str, float]] = Field(default_factory=dict)
    raw_sample: str = ""


class OpenAPIEndpointSummary(BaseModel):
    """Simplified OpenAPI endpoint for API explorer."""

    method: str
    path: str
    summary: str | None = None
    tags: list[str] = Field(default_factory=list)


class SettingsSummary(BaseModel):
    """Redacted application settings for the console."""

    app_name: str
    app_env: str
    api_prefix: str
    llm_default_model: str
    database_url_masked: str
    redis_url_masked: str
    prometheus_enabled: bool
    allowed_api_keys_count: int
