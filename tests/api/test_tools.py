"""Tests for tools API endpoints."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_list_tools(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.get("/v1/tools", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["tools"] == []
    assert body["total"] == 0
