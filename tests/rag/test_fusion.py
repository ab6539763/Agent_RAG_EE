"""Tests for RRF fusion."""

from __future__ import annotations

from uuid import uuid4

from src.rag.fusion import reciprocal_rank_fusion
from src.rag.models import ScoredChunk, TextChunk


def _chunk(cid: str, content: str) -> ScoredChunk:
    uid = uuid4()
    return ScoredChunk(
        chunk=TextChunk(
            id=uid,
            document_id=uuid4(),
            tenant_id="t1",
            content=content,
            chunk_index=0,
            token_count=1,
        ),
        vector_score=0.9 if cid == "a" else 0.5,
        bm25_score=0.5 if cid == "a" else 0.9,
    )


def test_rrf_merges_lists() -> None:
    """RRF should include chunks from both lists."""
    a = _chunk("a", "chunk a")
    b = _chunk("b", "chunk b")
    # reuse ids for distinct chunks
    list_a = [a]
    list_b = [b]
    fused = reciprocal_rank_fusion([list_a, list_b], top_k=2)
    assert len(fused) == 2
    assert all(item.rrf_score is not None for item in fused)
