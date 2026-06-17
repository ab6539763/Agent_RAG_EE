"""Platform console service — tests, load tests, and operations."""

from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from src import __version__
from src.core.config import Settings
from src.core.health import PlatformHealthChecker
from src.core.observability import HealthStatus
from src.platform.models import (
    ComponentOverview,
    JobStatus,
    LoadTestRequest,
    LoadTestResult,
    MetricsSummary,
    OpenAPIEndpointSummary,
    PlatformOverview,
    SettingsSummary,
    TestRunRequest,
    TestRunResult,
)


class PlatformConsoleService:
    """Orchestrates development, testing, and management operations."""

    def __init__(
        self,
        *,
        settings: Settings,
        health_checker: PlatformHealthChecker,
        project_root: Path | None = None,
    ) -> None:
        self._settings = settings
        self._health_checker = health_checker
        self._root = project_root or Path(__file__).resolve().parents[2]
        self._test_runs: dict[UUID, TestRunResult] = {}
        self._load_runs: dict[UUID, LoadTestResult] = {}
        self._job_lock = asyncio.Lock()

    async def get_overview(self) -> PlatformOverview:
        """Build dashboard overview from health checks."""
        liveness = await self._health_checker.check_liveness()
        readiness = await self._health_checker.check_readiness()
        components = [
            ComponentOverview(
                name=c.name,
                status=c.status.value,
                latency_ms=c.latency_ms,
                message=c.message,
            )
            for c in readiness.components
        ]
        return PlatformOverview(
            version=__version__,
            app_env=self._settings.app_env.value,
            health_status=liveness.status.value,
            ready_status=readiness.status.value,
            components=components,
            api_prefix=self._settings.api_prefix,
            allowed_features=[
                "agent_playground",
                "api_explorer",
                "test_runner",
                "load_test",
                "task_manager",
                "rag_manager",
                "metrics",
            ],
        )

    def get_settings_summary(self) -> SettingsSummary:
        """Return redacted settings for the console."""
        return SettingsSummary(
            app_name=self._settings.app_name,
            app_env=self._settings.app_env.value,
            api_prefix=self._settings.api_prefix,
            llm_default_model=self._settings.llm_default_model,
            database_url_masked=_mask_url(self._settings.database_url),
            redis_url_masked=_mask_url(self._settings.redis_url),
            prometheus_enabled=self._settings.prometheus_enabled,
            allowed_api_keys_count=len(self._settings.allowed_api_keys),
        )

    def list_openapi_endpoints(self, openapi_schema: dict[str, object]) -> list[OpenAPIEndpointSummary]:
        """Extract endpoint list from OpenAPI schema."""
        paths = openapi_schema.get("paths", {})
        if not isinstance(paths, dict):
            return []
        endpoints: list[OpenAPIEndpointSummary] = []
        for path, methods in paths.items():
            if not isinstance(methods, dict):
                continue
            for method, detail in methods.items():
                if method.startswith("x-") or not isinstance(detail, dict):
                    continue
                tags = detail.get("tags", [])
                endpoints.append(
                    OpenAPIEndpointSummary(
                        method=method.upper(),
                        path=str(path),
                        summary=detail.get("summary") or detail.get("operationId"),
                        tags=[str(t) for t in tags] if isinstance(tags, list) else [],
                    ),
                )
        return sorted(endpoints, key=lambda e: (e.path, e.method))

    async def run_tests(self, request: TestRunRequest) -> TestRunResult:
        """Run pytest asynchronously and store results."""
        run_id = uuid4()
        now = datetime.now(UTC)
        result = TestRunResult(
            id=run_id,
            status=JobStatus.RUNNING,
            created_at=now,
        )
        async with self._job_lock:
            self._test_runs[run_id] = result

        asyncio.create_task(self._execute_tests(run_id, request))
        return result

    async def get_test_run(self, run_id: UUID) -> TestRunResult | None:
        return self._test_runs.get(run_id)

    def list_test_runs(self, *, limit: int = 20) -> list[TestRunResult]:
        runs = sorted(self._test_runs.values(), key=lambda r: r.created_at, reverse=True)
        return runs[:limit]

    async def run_load_test(self, request: LoadTestRequest) -> LoadTestResult:
        """Run HTTP load test script asynchronously."""
        run_id = uuid4()
        now = datetime.now(UTC)
        result = LoadTestResult(id=run_id, status=JobStatus.RUNNING, created_at=now)
        async with self._job_lock:
            self._load_runs[run_id] = result

        asyncio.create_task(self._execute_load_test(run_id, request))
        return result

    async def get_load_test(self, run_id: UUID) -> LoadTestResult | None:
        return self._load_runs.get(run_id)

    def list_load_tests(self, *, limit: int = 20) -> list[LoadTestResult]:
        runs = sorted(self._load_runs.values(), key=lambda r: r.created_at, reverse=True)
        return runs[:limit]

    async def get_metrics_summary(self, metrics_text: str) -> MetricsSummary:
        """Parse Prometheus text exposition into highlights."""
        counters: dict[str, float] = {}
        histograms: dict[str, dict[str, float]] = {}

        for line in metrics_text.splitlines():
            if line.startswith("#") or not line.strip():
                continue
            if "{" in line:
                match = re.match(r"^([a-zA-Z_:][a-zA-Z0-9_:]*)\{", line)
                if not match:
                    continue
                name = match.group(1)
            else:
                parts = line.split()
                if len(parts) < 2:
                    continue
                name = parts[0]
                try:
                    value = float(parts[1])
                except ValueError:
                    continue
                if name.endswith("_total") or name.endswith("_created"):
                    counters[name] = value
                continue

            if "_bucket" in line or "_sum" in line or "_count" in line:
                base = name.rsplit("_", 1)[0] if "_bucket" in name else name
                histograms.setdefault(base, {})

        # Keep only agent_platform prefixed counters
        for line in metrics_text.splitlines():
            if line.startswith("agent_platform_") and "{" not in line:
                parts = line.split()
                if len(parts) >= 2:
                    try:
                        counters[parts[0]] = float(parts[1])
                    except ValueError:
                        pass

        return MetricsSummary(
            counters=counters,
            histograms=histograms,
            raw_sample=metrics_text[:4000],
        )

    async def _execute_tests(self, run_id: UUID, request: TestRunRequest) -> None:
        result = self._test_runs[run_id]
        start = time.perf_counter()
        cmd = ["python3", "-m", "pytest", *request.paths, "-q", "--tb=short"]
        if request.coverage:
            cmd.extend(["--cov=src", "--cov-report=term-missing", "--cov-fail-under=0"])
        if request.markers:
            cmd.extend(["-m", request.markers])
        cmd.extend(request.extra_args)

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=self._root,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        stdout, _ = await proc.communicate()
        output = stdout.decode("utf-8", errors="replace")
        duration = time.perf_counter() - start

        passed, failed, errors, skipped = _parse_pytest_summary(output)
        coverage = _parse_coverage(output)

        result.status = JobStatus.COMPLETED if proc.returncode == 0 else JobStatus.FAILED
        result.exit_code = proc.returncode
        result.passed = passed
        result.failed = failed
        result.errors = errors
        result.skipped = skipped
        result.duration_seconds = round(duration, 2)
        result.coverage_percent = coverage
        result.output = output[-50_000:]
        result.completed_at = datetime.now(UTC)

    async def _execute_load_test(self, run_id: UUID, request: LoadTestRequest) -> None:
        result = self._load_runs[run_id]
        script = self._root / "deploy" / "scripts" / "load_test.py"
        out_file = self._root / "tmp" / f"loadtest-{run_id}.json"
        out_file.parent.mkdir(parents=True, exist_ok=True)

        base_url = request.base_url or f"http://127.0.0.1:{self._settings.api_port}"
        api_key = request.api_key or (
            self._settings.allowed_api_keys[0] if self._settings.allowed_api_keys else "test-api-key"
        )

        cmd = [
            "python3",
            str(script),
            "--base-url",
            base_url,
            "--api-key",
            api_key,
            "--concurrency",
            str(request.concurrency),
            "--requests",
            str(request.requests),
            "--output",
            str(out_file),
        ]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=self._root,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        stdout, _ = await proc.communicate()

        report: dict[str, object] = {}
        if out_file.exists():
            report = json.loads(out_file.read_text(encoding="utf-8"))
        else:
            report = {"error": stdout.decode("utf-8", errors="replace")[-5000:]}

        result.status = JobStatus.COMPLETED if proc.returncode == 0 else JobStatus.FAILED
        result.report = report
        result.completed_at = datetime.now(UTC)


def _mask_url(url: str) -> str:
    if "@" in url:
        prefix, rest = url.split("@", 1)
        return f"{prefix.split('://')[0]}://***@{rest}"
    return url[:20] + "***" if len(url) > 20 else url


def _parse_pytest_summary(output: str) -> tuple[int, int, int, int]:
    passed = failed = errors = skipped = 0
    for line in output.splitlines():
        if " passed" in line or " failed" in line or " error" in line:
            m = re.search(r"(\d+) passed", line)
            if m:
                passed = int(m.group(1))
            m = re.search(r"(\d+) failed", line)
            if m:
                failed = int(m.group(1))
            m = re.search(r"(\d+) error", line)
            if m:
                errors = int(m.group(1))
            m = re.search(r"(\d+) skipped", line)
            if m:
                skipped = int(m.group(1))
    return passed, failed, errors, skipped


def _parse_coverage(output: str) -> float | None:
    for line in output.splitlines():
        if "TOTAL" in line and "%" in line:
            m = re.search(r"(\d+)%", line)
            if m:
                return float(m.group(1))
    return None
