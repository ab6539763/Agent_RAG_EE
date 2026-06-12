"""RAG service interface for document management and search."""

from __future__ import annotations

from abc import ABC, abstractmethod
from uuid import UUID

from src.api.schemas.rag import DocumentResponse, SearchRequest, SearchResponse


class RAGService(ABC):
    """Orchestrates RAG pipeline operations with tenant isolation."""

    @abstractmethod
    async def upload_document(
        self,
        content: bytes,
        filename: str,
        content_type: str,
        tenant_id: str,
        metadata: dict[str, object] | None = None,
    ) -> DocumentResponse:
        """Upload and ingest a document."""
        ...

    @abstractmethod
    async def search(self, request: SearchRequest, tenant_id: str) -> SearchResponse:
        """Search the RAG index."""
        ...

    @abstractmethod
    async def get_document(self, document_id: UUID, tenant_id: str) -> DocumentResponse:
        """Get document metadata."""
        ...

    @abstractmethod
    async def delete_document(self, document_id: UUID, tenant_id: str) -> bool:
        """Delete a document and its index."""
        ...

    @abstractmethod
    async def list_documents(
        self,
        tenant_id: str,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> list[DocumentResponse]:
        """List documents for a tenant."""
        ...
