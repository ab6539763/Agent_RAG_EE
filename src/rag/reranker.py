"""Lightweight composite reranker for retrieval results."""

from __future__ import annotations

import re

from src.rag.models import ScoredChunk
from src.rag.retriever import Reranker


class CompositeReranker(Reranker):
    """Rerank by combining RRF, vector, BM25, and lexical overlap scores."""

    async def rerank(
        self,
        query: str,
        chunks: list[ScoredChunk],
        *,
        top_k: int = 5,
    ) -> list[ScoredChunk]:
        """Score and return top-k chunks."""
        query_terms = set(re.findall(r"\w+", query.lower()))
        scored: list[tuple[float, ScoredChunk]] = []

        for item in chunks:
            content_terms = set(re.findall(r"\w+", item.chunk.content.lower()))
            overlap = len(query_terms & content_terms) / max(len(query_terms), 1)
            composite = (
                (item.rrf_score or 0) * 0.5
                + (item.vector_score or 0) * 0.25
                + (item.bm25_score or 0) * 0.15
                + overlap * 0.10
            )
            scored.append((composite, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        results: list[ScoredChunk] = []
        for score, item in scored[:top_k]:
            results.append(
                ScoredChunk(
                    chunk=item.chunk,
                    vector_score=item.vector_score,
                    bm25_score=item.bm25_score,
                    rrf_score=item.rrf_score,
                    rerank_score=score,
                ),
            )
        return results
