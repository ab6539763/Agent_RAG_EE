"""Default RAG pipeline implementation."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select

from src.core.config import Settings
from src.infrastructure.db.models import DocumentChunkModel, DocumentModel
from src.infrastructure.db.session import AsyncDatabaseSessionFactory
from src.llm.models import EmbeddingRequest
from src.llm.provider import LLMProvider
from src.rag.chunker import RecursiveTextChunker
from src.rag.models import Document, DocumentStatus, SearchQuery, SearchResult
from src.rag.parser import TextDocumentParser
from src.rag.pipeline import RAGPipeline
from src.rag.retriever import HybridRetriever, Reranker


class DefaultRAGPipeline(RAGPipeline):
    """Full RAG pipeline with ingestion, hybrid search, and reranking."""

    def __init__(
        self,
        *,
        db_factory: AsyncDatabaseSessionFactory,
        llm: LLMProvider,
        retriever: HybridRetriever,
        reranker: Reranker,
        settings: Settings,
    ) -> None:
        self._db_factory = db_factory
        self._llm = llm
        self._retriever = retriever
        self._reranker = reranker
        self._settings = settings
        self._parser = TextDocumentParser()
        self._chunker = RecursiveTextChunker(settings)

    async def ingest(
        self,
        content: bytes,
        filename: str,
        content_type: str,
        tenant_id: str,
        metadata: dict[str, object] | None = None,
    ) -> Document:
        """Parse, chunk, embed, and index a document synchronously."""
        doc_id = uuid4()
        doc = Document(
            id=doc_id,
            tenant_id=tenant_id,
            filename=filename,
            content_type=content_type,
            size_bytes=len(content),
            status=DocumentStatus.PROCESSING,
            metadata=dict(metadata or {}),
        )

        async with self._db_factory.session() as session:
            model = DocumentModel(
                id=doc_id,
                tenant_id=tenant_id,
                filename=filename,
                content_type=content_type,
                size_bytes=len(content),
                status=DocumentStatus.PROCESSING.value,
                metadata_=dict(metadata or {}),
            )
            session.add(model)

        try:
            text = await self._parser.parse(content, content_type)
            chunks = self._chunker.chunk(
                text,
                metadata={"tenant_id": tenant_id, "source": filename, **dict(metadata or {})},
            )
            if not chunks:
                raise ValueError("Document produced no chunks")

            texts = [c.content for c in chunks]
            embed_resp = await self._llm.aembed(EmbeddingRequest(texts=texts))

            async with self._db_factory.session() as session:
                for chunk, embedding in zip(chunks, embed_resp.embeddings, strict=True):
                    session.add(
                        DocumentChunkModel(
                            id=chunk.id,
                            document_id=doc_id,
                            tenant_id=tenant_id,
                            content=chunk.content,
                            embedding=embedding,
                            chunk_index=chunk.chunk_index,
                            token_count=chunk.token_count,
                            metadata_=chunk.metadata,
                        ),
                    )
                doc_model = await session.get(DocumentModel, doc_id)
                if doc_model:
                    doc_model.status = DocumentStatus.INDEXED.value
                    doc_model.chunk_count = len(chunks)
                    doc_model.indexed_at = datetime.now(UTC)

            return Document(
                id=doc_id,
                tenant_id=tenant_id,
                filename=filename,
                content_type=content_type,
                size_bytes=len(content),
                status=DocumentStatus.INDEXED,
                chunk_count=len(chunks),
                metadata=dict(metadata or {}),
                indexed_at=datetime.now(UTC),
            )
        except Exception as exc:
            async with self._db_factory.session() as session:
                doc_model = await session.get(DocumentModel, doc_id)
                if doc_model:
                    doc_model.status = DocumentStatus.FAILED.value
                    doc_model.error = str(exc)
            return Document(
                id=doc_id,
                tenant_id=tenant_id,
                filename=filename,
                content_type=content_type,
                size_bytes=len(content),
                status=DocumentStatus.FAILED,
                error=str(exc),
                metadata=dict(metadata or {}),
            )

    async def search(self, query: SearchQuery) -> SearchResult:
        """Hybrid search with reranking."""
        start = time.perf_counter()
        candidates = await self._retriever.search(query)
        reranked = await self._reranker.rerank(
            query.query,
            candidates,
            top_k=self._settings.rag_rerank_top_k,
        )
        duration_ms = (time.perf_counter() - start) * 1000
        return SearchResult(
            query=query.query,
            chunks=reranked[: query.top_k],
            total_candidates=len(candidates),
            duration_ms=duration_ms,
        )

    async def get_document(self, document_id: UUID, tenant_id: str) -> Document | None:
        """Get document metadata."""
        async with self._db_factory.session() as session:
            model = await session.get(DocumentModel, document_id)
        if model is None or model.tenant_id != tenant_id:
            return None
        return _to_document(model)

    async def delete_document(self, document_id: UUID, tenant_id: str) -> bool:
        """Delete document and all chunks."""
        async with self._db_factory.session() as session:
            model = await session.get(DocumentModel, document_id)
            if model is None or model.tenant_id != tenant_id:
                return False
            await session.delete(model)
        return True

    async def list_documents(
        self,
        tenant_id: str,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Document]:
        """List documents for a tenant."""
        async with self._db_factory.session() as session:
            stmt = (
                select(DocumentModel)
                .where(DocumentModel.tenant_id == tenant_id)
                .order_by(DocumentModel.created_at.desc())
                .offset(offset)
                .limit(limit)
            )
            models = (await session.execute(stmt)).scalars().all()
        return [_to_document(m) for m in models]


def _to_document(model: DocumentModel) -> Document:
    return Document(
        id=model.id,
        tenant_id=model.tenant_id,
        filename=model.filename,
        content_type=model.content_type,
        size_bytes=model.size_bytes,
        status=DocumentStatus(model.status),
        chunk_count=model.chunk_count,
        metadata=model.metadata_,
        error=model.error,
        created_at=model.created_at,
        indexed_at=model.indexed_at,
    )
