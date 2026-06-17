"""Tests for hybrid retriever degradation."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.exceptions import CircuitBreakerOpenError
from src.rag.models import SearchQuery
from src.rag.retrievers.hybrid import DefaultHybridRetriever


@pytest.mark.asyncio
async def test_hybrid_falls_back_to_bm25_when_embedding_fails() -> None:
    """Search should succeed with BM25-only when LLM embedding is unavailable."""
    llm = AsyncMock()
    llm.aembed = AsyncMock(
        side_effect=CircuitBreakerOpenError(
            "Circuit breaker open",
            details={"provider": "openai/text-embedding-3-small"},
        ),
    )

    bm25_chunk = MagicMock()
    bm25_chunk.rrf_score = None
    bm25_chunk.bm25_score = 0.8

    vector = AsyncMock()
    bm25 = AsyncMock()
    bm25.search = AsyncMock(return_value=[bm25_chunk])

    settings = MagicMock(
        rag_vector_top_k=20,
        rag_bm25_top_k=20,
        rag_rerank_top_k=5,
    )

    retriever = DefaultHybridRetriever(vector, bm25, llm, settings)
    result = await retriever.search(SearchQuery(query="hello", tenant_id="tenant-1", top_k=3))

    assert result == [bm25_chunk]
    vector.search.assert_not_called()
    bm25.search.assert_awaited_once()
