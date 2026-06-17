"""Tests for RAG API endpoints."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_rag_search(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.post(
        "/v1/rag/search",
        headers=auth_headers,
        json={"query": "test query"},
    )
    assert response.status_code == 200
    assert response.json()["query"] == "test"


@pytest.mark.asyncio
async def test_rag_list_documents(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.get("/v1/rag/documents", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["total"] == 0
