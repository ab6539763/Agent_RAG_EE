"""Default RAG service implementation."""

from __future__ import annotations

from uuid import UUID

from src.api.schemas.rag import DocumentResponse, SearchChunkResponse, SearchRequest, SearchResponse
from src.core.exceptions import DocumentNotFoundError
from src.rag.models import SearchQuery
from src.rag.pipeline import RAGPipeline
from src.service.rag_service import RAGService


class DefaultRAGService(RAGService):
    """Orchestrates RAG pipeline operations with tenant isolation."""

    def __init__(self, pipeline: RAGPipeline) -> None:
        self._pipeline = pipeline

    async def upload_document(
        self,
        content: bytes,
        filename: str,
        content_type: str,
        tenant_id: str,
        metadata: dict[str, object] | None = None,
    ) -> DocumentResponse:
        document = await self._pipeline.ingest(
            content,
            filename,
            content_type,
            tenant_id,
            metadata,
        )
        return self._to_response(document)

    async def search(self, request: SearchRequest, tenant_id: str) -> SearchResponse:
        result = await self._pipeline.search(
            SearchQuery(
                query=request.query,
                tenant_id=tenant_id,
                document_ids=request.document_ids,
                top_k=request.top_k,
                min_score=request.min_score,
                filters=request.filters,
            ),
        )
        chunks = [
            SearchChunkResponse(
                content=scored.chunk.content,
                document_id=scored.chunk.document_id,
                chunk_index=scored.chunk.chunk_index,
                score=scored.rerank_score or scored.rrf_score or scored.vector_score or 0.0,
                metadata=scored.chunk.metadata,
            )
            for scored in result.chunks
        ]
        return SearchResponse(
            query=result.query,
            chunks=chunks,
            total_candidates=result.total_candidates,
            duration_ms=result.duration_ms,
        )

    async def get_document(self, document_id: UUID, tenant_id: str) -> DocumentResponse:
        document = await self._pipeline.get_document(document_id, tenant_id)
        if document is None:
            raise DocumentNotFoundError(f"Document {document_id} not found")
        return self._to_response(document)

    async def delete_document(self, document_id: UUID, tenant_id: str) -> bool:
        deleted = await self._pipeline.delete_document(document_id, tenant_id)
        if not deleted:
            raise DocumentNotFoundError(f"Document {document_id} not found")
        return True

    async def list_documents(
        self,
        tenant_id: str,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> list[DocumentResponse]:
        documents = await self._pipeline.list_documents(tenant_id, offset=offset, limit=limit)
        return [self._to_response(doc) for doc in documents]

    @staticmethod
    def _to_response(document) -> DocumentResponse:
        return DocumentResponse(
            id=document.id,
            filename=document.filename,
            content_type=document.content_type,
            size_bytes=document.size_bytes,
            status=document.status,
            chunk_count=document.chunk_count,
            metadata=document.metadata,
            error=document.error,
            created_at=document.created_at,
            indexed_at=document.indexed_at,
        )
