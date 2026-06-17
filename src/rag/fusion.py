"""Reciprocal Rank Fusion for hybrid retrieval."""

from __future__ import annotations

from uuid import UUID

from src.rag.models import ScoredChunk

RRF_K = 60


def reciprocal_rank_fusion(
    ranked_lists: list[list[ScoredChunk]],
    *,
    top_k: int = 20,
) -> list[ScoredChunk]:
    """Fuse multiple ranked lists using Reciprocal Rank Fusion."""
    scores: dict[UUID, float] = {}
    chunk_map: dict[UUID, ScoredChunk] = {}

    for ranked in ranked_lists:
        for rank, item in enumerate(ranked):
            chunk_id = item.chunk.id
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank + 1)
            if chunk_id not in chunk_map:
                chunk_map[chunk_id] = item

    sorted_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)[:top_k]
    results: list[ScoredChunk] = []
    for cid in sorted_ids:
        base = chunk_map[cid]
        results.append(
            ScoredChunk(
                chunk=base.chunk,
                vector_score=base.vector_score,
                bm25_score=base.bm25_score,
                rrf_score=scores[cid],
                rerank_score=base.rerank_score,
            ),
        )
    return results
