"""Hybrid retriever combining vector and BM25 search."""

from __future__ import annotations

from src.core.config import Settings
from src.llm.models import EmbeddingRequest
from src.llm.provider import LLMProvider
from src.rag.fusion import reciprocal_rank_fusion
from src.rag.models import ScoredChunk, SearchQuery
from src.rag.retriever import BM25Retriever, HybridRetriever, VectorRetriever


class DefaultHybridRetriever(HybridRetriever):
    """Hybrid retrieval with Reciprocal Rank Fusion."""

    def __init__(
        self,
        vector: VectorRetriever,
        bm25: BM25Retriever,
        llm: LLMProvider,
        settings: Settings,
    ) -> None:
        self._vector = vector
        self._bm25 = bm25
        self._llm = llm
        self._settings = settings

    async def search(self, search_query: SearchQuery) -> list[ScoredChunk]:
        """Run vector + BM25 retrieval and fuse with RRF."""
        embedding_resp = await self._llm.aembed(
            EmbeddingRequest(texts=[search_query.query]),
        )
        query_embedding = embedding_resp.embeddings[0]

        vector_results = await self._vector.search(
            query_embedding,
            tenant_id=search_query.tenant_id,
            document_ids=search_query.document_ids,
            top_k=self._settings.rag_vector_top_k,
        )
        bm25_results = await self._bm25.search(
            search_query.query,
            tenant_id=search_query.tenant_id,
            document_ids=search_query.document_ids,
            top_k=self._settings.rag_bm25_top_k,
        )

        fused = reciprocal_rank_fusion(
            [vector_results, bm25_results],
            top_k=max(search_query.top_k, self._settings.rag_rerank_top_k),
        )
        return [c for c in fused if (c.rrf_score or 0) >= search_query.min_score]
