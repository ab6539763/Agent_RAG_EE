"""Tests for platform console API."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_platform_overview_without_key_in_dev(client: AsyncClient) -> None:
    """Development mode allows console API without credentials."""
    response = await client.get("/platform/overview")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_platform_overview(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    response = await client.get("/platform/overview", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["version"] == "0.1.0"
    assert "health_status" in body


@pytest.mark.asyncio
async def test_platform_settings(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    response = await client.get("/platform/settings", headers=auth_headers)
    assert response.status_code == 200
    assert "app_name" in response.json()


@pytest.mark.asyncio
async def test_platform_endpoints(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    response = await client.get("/platform/endpoints", headers=auth_headers)
    assert response.status_code == 200
    endpoints = response.json()
    assert isinstance(endpoints, list)
    assert len(endpoints) > 0


@pytest.mark.asyncio
async def test_console_static(client: AsyncClient) -> None:
    response = await client.get("/console/")
    assert response.status_code == 200
    assert "Agent Platform" in response.text


@pytest.mark.asyncio
async def test_platform_requires_auth(production_client: AsyncClient) -> None:
    response = await production_client.get("/platform/overview")
    assert response.status_code == 401
