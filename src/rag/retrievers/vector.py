"""pgvector-based vector retriever."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select

from src.infrastructure.db.models import DocumentChunkModel
from src.infrastructure.db.session import AsyncDatabaseSessionFactory
from src.rag.models import ScoredChunk, TextChunk
from src.rag.retriever import VectorRetriever


class PgVectorRetriever(VectorRetriever):
    """Retrieve document chunks by cosine similarity."""

    def __init__(self, db_factory: AsyncDatabaseSessionFactory) -> None:
        self._db_factory = db_factory

    async def search(
        self,
        query_embedding: list[float],
        *,
        tenant_id: str,
        document_ids: list[UUID] | None = None,
        top_k: int = 20,
    ) -> list[ScoredChunk]:
        """Search chunks by vector similarity."""
        async with self._db_factory.session() as session:
            distance = DocumentChunkModel.embedding.cosine_distance(query_embedding)
            stmt = (
                select(DocumentChunkModel, distance.label("distance"))
                .where(DocumentChunkModel.tenant_id == tenant_id)
                .order_by(distance)
                .limit(top_k)
            )
            if document_ids:
                stmt = stmt.where(DocumentChunkModel.document_id.in_(document_ids))
            rows = (await session.execute(stmt)).all()

        return [_to_scored_chunk(model, vector_score=1.0 - float(dist)) for model, dist in rows]


def _to_scored_chunk(model: DocumentChunkModel, *, vector_score: float | None = None, bm25_score: float | None = None) -> ScoredChunk:
    return ScoredChunk(
        chunk=TextChunk(
            id=model.id,
            document_id=model.document_id,
            tenant_id=model.tenant_id,
            content=model.content,
            chunk_index=model.chunk_index,
            token_count=model.token_count,
            metadata=model.metadata_,
        ),
        vector_score=vector_score,
        bm25_score=bm25_score,
    )
