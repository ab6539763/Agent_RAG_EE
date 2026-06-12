"""RAG pipeline interface for document ingestion and search."""

from __future__ import annotations

from abc import ABC, abstractmethod
from uuid import UUID

from src.rag.models import Document, SearchQuery, SearchResult


class RAGPipeline(ABC):
    """Abstract RAG pipeline orchestrating ingestion and retrieval.

    Ingestion flow: parse → chunk → embed → index (vector + BM25)
    Search flow: hybrid retrieve → rerank → return
    """

    @abstractmethod
    async def ingest(
        self,
        content: bytes,
        filename: str,
        content_type: str,
        tenant_id: str,
        metadata: dict[str, object] | None = None,
    ) -> Document:
        """Ingest a document into the RAG index.

        This is typically an async operation for large documents.
        Returns immediately with PENDING status; indexing happens in background.
        """
        ...

    @abstractmethod
    async def search(self, query: SearchQuery) -> SearchResult:
        """Search the RAG index with hybrid retrieval and reranking."""
        ...

    @abstractmethod
    async def get_document(self, document_id: UUID, tenant_id: str) -> Document | None:
        """Get document metadata by ID."""
        ...

    @abstractmethod
    async def delete_document(self, document_id: UUID, tenant_id: str) -> bool:
        """Delete a document and all its chunks from the index."""
        ...

    @abstractmethod
    async def list_documents(
        self,
        tenant_id: str,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Document]:
        """List documents for a tenant."""
        ...
