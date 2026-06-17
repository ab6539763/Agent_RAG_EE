"""Tests for agent API endpoints."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_run_agent_requires_auth(production_client: AsyncClient) -> None:
    response = await production_client.post(
        "/v1/agents/run",
        json={"message": "Hello", "stream": False},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_run_agent_non_streaming(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.post(
        "/v1/agents/run",
        headers=auth_headers,
        json={"message": "Hello", "stream": False},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Hello from agent"
    assert body["session_id"] == "sess_test"


@pytest.mark.asyncio
async def test_run_agent_sse(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.post(
        "/v1/agents/run",
        headers=auth_headers,
        json={"message": "Hello", "stream": True},
    )
    assert response.status_code == 200
    assert "text/event-stream" in response.headers.get("content-type", "")
    assert "run_started" in response.text
    assert "Hello from agent" in response.text


@pytest.mark.asyncio
async def test_submit_task(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.post(
        "/v1/agents/tasks",
        headers=auth_headers,
        json={"message": "Long running task"},
    )
    assert response.status_code == 202
    assert response.json()["status"] == "pending"
