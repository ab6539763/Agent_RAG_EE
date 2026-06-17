"""PostgreSQL full-text BM25-style retriever."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select

from src.infrastructure.db.models import DocumentChunkModel
from src.infrastructure.db.session import AsyncDatabaseSessionFactory
from src.rag.models import ScoredChunk
from src.rag.retriever import BM25Retriever
from src.rag.retrievers.vector import _to_scored_chunk


class PostgresBM25Retriever(BM25Retriever):
    """Retrieve document chunks using PostgreSQL ts_rank."""

    def __init__(self, db_factory: AsyncDatabaseSessionFactory) -> None:
        self._db_factory = db_factory

    async def search(
        self,
        query: str,
        *,
        tenant_id: str,
        document_ids: list[UUID] | None = None,
        top_k: int = 20,
    ) -> list[ScoredChunk]:
        """Search chunks by BM25-style full-text ranking."""
        ts_query = func.plainto_tsquery("english", query)
        ts_vector = func.to_tsvector("english", DocumentChunkModel.content)
        rank = func.ts_rank(ts_vector, ts_query).label("rank")

        async with self._db_factory.session() as session:
            stmt = (
                select(DocumentChunkModel, rank)
                .where(
                    DocumentChunkModel.tenant_id == tenant_id,
                    ts_vector.op("@@")(ts_query),
                )
                .order_by(rank.desc())
                .limit(top_k)
            )
            if document_ids:
                stmt = stmt.where(DocumentChunkModel.document_id.in_(document_ids))
            rows = (await session.execute(stmt)).all()

        return [_to_scored_chunk(model, bm25_score=float(rank_score)) for model, rank_score in rows]
