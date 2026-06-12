"""Retriever and reranker interfaces for the RAG pipeline."""

from __future__ import annotations

from abc import ABC, abstractmethod
from uuid import UUID

from src.rag.models import ScoredChunk, SearchQuery, TextChunk


class VectorRetriever(ABC):
    """Vector similarity search using pgvector."""

    @abstractmethod
    async def search(
        self,
        query_embedding: list[float],
        *,
        tenant_id: str,
        document_ids: list[UUID] | None = None,
        top_k: int = 20,
    ) -> list[ScoredChunk]:
        """Search by vector similarity."""
        ...


class BM25Retriever(ABC):
    """BM25 full-text search using PostgreSQL tsvector."""

    @abstractmethod
    async def search(
        self,
        query: str,
        *,
        tenant_id: str,
        document_ids: list[UUID] | None = None,
        top_k: int = 20,
    ) -> list[ScoredChunk]:
        """Search by BM25 keyword relevance."""
        ...


class HybridRetriever(ABC):
    """Combines vector and BM25 retrieval with Reciprocal Rank Fusion."""

    @abstractmethod
    async def search(self, search_query: SearchQuery) -> list[ScoredChunk]:
        """Execute hybrid search and return fused results."""
        ...


class Reranker(ABC):
    """Cross-encoder reranker for refining retrieval results."""

    @abstractmethod
    async def rerank(
        self,
        query: str,
        chunks: list[ScoredChunk],
        *,
        top_k: int = 5,
    ) -> list[ScoredChunk]:
        """Rerank chunks by cross-encoder relevance score."""
        ...


class DocumentParser(ABC):
    """Parse raw documents into plain text."""

    @abstractmethod
    async def parse(self, content: bytes, content_type: str) -> str:
        """Extract text content from a raw document."""
        ...

    @abstractmethod
    def supported_types(self) -> list[str]:
        """Return list of supported MIME types."""
        ...


class TextChunker(ABC):
    """Split text into chunks for embedding and indexing."""

    @abstractmethod
    def chunk(self, text: str, metadata: dict[str, object] | None = None) -> list[TextChunk]:
        """Split text into chunks with metadata preservation."""
        ...
