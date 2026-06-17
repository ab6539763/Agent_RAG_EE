"""Tests for composite reranker."""

from __future__ import annotations

from uuid import uuid4

import pytest

from src.rag.models import ScoredChunk, TextChunk
from src.rag.reranker import CompositeReranker


def _scored(content: str, rrf: float) -> ScoredChunk:
    return ScoredChunk(
        chunk=TextChunk(
            id=uuid4(),
            document_id=uuid4(),
            tenant_id="t1",
            content=content,
            chunk_index=0,
            token_count=5,
        ),
        rrf_score=rrf,
        vector_score=0.5,
        bm25_score=0.5,
    )


@pytest.mark.asyncio
async def test_rerank_orders_by_relevance() -> None:
    """Higher composite score chunks should rank first."""
    reranker = CompositeReranker()
    chunks = [
        _scored("unrelated content", 0.1),
        _scored("machine learning and neural networks", 0.8),
    ]
    result = await reranker.rerank("machine learning", chunks, top_k=1)
    assert len(result) == 1
    assert "machine learning" in result[0].chunk.content
    assert result[0].rerank_score is not None
