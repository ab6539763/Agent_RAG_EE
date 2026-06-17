#!/usr/bin/env python3
"""Simple HTTP load test for agent-platform API endpoints."""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from dataclasses import dataclass, field

import httpx


@dataclass
class EndpointResult:
    name: str
    total: int = 0
    success: int = 0
    failures: int = 0
    latencies_ms: list[float] = field(default_factory=list)
    errors: dict[str, int] = field(default_factory=dict)

    def record(self, ok: bool, latency_ms: float, error: str | None = None) -> None:
        self.total += 1
        self.latencies_ms.append(latency_ms)
        if ok:
            self.success += 1
        else:
            self.failures += 1
            key = error or "unknown"
            self.errors[key] = self.errors.get(key, 0) + 1

    def summary(self) -> dict[str, object]:
        lat = sorted(self.latencies_ms)
        p95 = lat[int(len(lat) * 0.95) - 1] if lat else 0.0
        p99 = lat[int(len(lat) * 0.99) - 1] if lat else 0.0
        return {
            "name": self.name,
            "total": self.total,
            "success": self.success,
            "failures": self.failures,
            "success_rate": round(self.success / self.total, 4) if self.total else 0.0,
            "latency_ms": {
                "min": round(min(lat), 2) if lat else 0.0,
                "avg": round(statistics.mean(lat), 2) if lat else 0.0,
                "p95": round(p95, 2),
                "p99": round(p99, 2),
                "max": round(max(lat), 2) if lat else 0.0,
            },
            "errors": self.errors,
        }


async def hit_endpoint(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: dict[str, object] | None = None,
) -> tuple[bool, float, str | None]:
    start = time.perf_counter()
    try:
        response = await client.request(method, path, headers=headers, json=json_body, timeout=30.0)
        latency = (time.perf_counter() - start) * 1000
        if response.status_code < 400:
            return True, latency, None
        return False, latency, f"HTTP {response.status_code}"
    except Exception as exc:
        latency = (time.perf_counter() - start) * 1000
        return False, latency, type(exc).__name__


async def worker(
    client: httpx.AsyncClient,
    api_key: str,
    results: dict[str, EndpointResult],
    semaphore: asyncio.Semaphore,
    iterations: int,
) -> None:
    headers = {"X-API-Key": api_key}
    endpoints = [
        ("GET", "/health", None, None, "health"),
        ("GET", "/ready", None, None, "ready"),
        ("GET", "/metrics", None, None, "metrics"),
        ("GET", "/v1/tools", headers, None, "tools"),
        ("GET", "/console/", None, None, "console"),
        ("GET", "/platform/overview", headers, None, "platform_overview"),
        (
            "POST",
            "/v1/rag/search",
            headers,
            {"query": "load test query", "top_k": 3},
            "rag_search",
        ),
    ]

    for _ in range(iterations):
        for method, path, hdrs, body, name in endpoints:
            async with semaphore:
                ok, latency, err = await hit_endpoint(client, method, path, headers=hdrs, json_body=body)
                results[name].record(ok, latency, err)


async def run_load_test(
    base_url: str,
    api_key: str,
    concurrency: int,
    total_requests: int,
) -> dict[str, object]:
    per_worker = max(1, total_requests // concurrency)
    results = {
        "health": EndpointResult("health"),
        "ready": EndpointResult("ready"),
        "metrics": EndpointResult("metrics"),
        "tools": EndpointResult("tools"),
        "console": EndpointResult("console"),
        "platform_overview": EndpointResult("platform_overview"),
        "rag_search": EndpointResult("rag_search"),
    }
    semaphore = asyncio.Semaphore(concurrency)
    limits = httpx.Limits(max_connections=concurrency * 2, max_keepalive_connections=concurrency)

    start = time.perf_counter()
    async with httpx.AsyncClient(base_url=base_url, limits=limits) as client:
        tasks = [
            worker(client, api_key, results, semaphore, per_worker)
            for _ in range(concurrency)
        ]
        await asyncio.gather(*tasks)
    duration = time.perf_counter() - start

    endpoint_summaries = [results[key].summary() for key in results]
    total_calls = sum(item["total"] for item in endpoint_summaries)  # type: ignore[arg-type]
    total_failures = sum(item["failures"] for item in endpoint_summaries)  # type: ignore[arg-type]

    return {
        "base_url": base_url,
        "concurrency": concurrency,
        "duration_seconds": round(duration, 2),
        "total_requests": total_calls,
        "total_failures": total_failures,
        "requests_per_second": round(total_calls / duration, 2) if duration else 0.0,
        "endpoints": endpoint_summaries,
        "passed": total_failures == 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Agent Platform load test")
    parser.add_argument("--base-url", default="http://127.0.0.1:18080")
    parser.add_argument("--api-key", default="k8s-loadtest-api-key")
    parser.add_argument("--concurrency", type=int, default=50)
    parser.add_argument("--requests", type=int, default=2000)
    parser.add_argument("--output", default="/tmp/loadtest-report.json")
    args = parser.parse_args()

    report = asyncio.run(
        run_load_test(args.base_url, args.api_key, args.concurrency, args.requests),
    )
    with open(args.output, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
