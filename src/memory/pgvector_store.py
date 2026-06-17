"""PostgreSQL pgvector-backed long-term memory."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import delete, select

from src.infrastructure.db.models import MemoryChunkModel, MemorySummaryModel
from src.infrastructure.db.session import AsyncDatabaseSessionFactory
from src.memory.models import MemoryChunk, MemorySummary
from src.memory.store import LongTermMemory


class PgVectorLongTermMemory(LongTermMemory):
    """Long-term semantic memory using pgvector cosine similarity."""

    def __init__(self, db_factory: AsyncDatabaseSessionFactory) -> None:
        self._db_factory = db_factory

    async def store(self, chunk: MemoryChunk) -> UUID:
        """Persist a memory chunk with embedding."""
        chunk_id = chunk.id or uuid4()
        async with self._db_factory.session() as session:
            model = MemoryChunkModel(
                id=chunk_id,
                session_id=chunk.session_id,
                tenant_id=chunk.tenant_id,
                content=chunk.content,
                embedding=chunk.embedding or [],
                metadata_=chunk.metadata,
            )
            session.add(model)
        return chunk_id

    async def search(
        self,
        query_embedding: list[float],
        *,
        tenant_id: str,
        session_id: str | None = None,
        top_k: int = 5,
        min_score: float = 0.7,
    ) -> list[MemoryChunk]:
        """Semantic search using cosine distance (converted to similarity score)."""
        async with self._db_factory.session() as session:
            distance = MemoryChunkModel.embedding.cosine_distance(query_embedding)
            stmt = (
                select(MemoryChunkModel, distance.label("distance"))
                .where(MemoryChunkModel.tenant_id == tenant_id)
                .order_by(distance)
                .limit(top_k)
            )
            if session_id is not None:
                stmt = stmt.where(MemoryChunkModel.session_id == session_id)

            rows = (await session.execute(stmt)).all()

        results: list[MemoryChunk] = []
        for model, dist in rows:
            score = 1.0 - float(dist)
            if score < min_score:
                continue
            results.append(
                MemoryChunk(
                    id=model.id,
                    session_id=model.session_id,
                    tenant_id=model.tenant_id,
                    content=model.content,
                    metadata=model.metadata_,
                    score=score,
                    created_at=model.created_at,
                ),
            )
        return results

    async def store_summary(self, summary: MemorySummary) -> None:
        """Upsert the latest summary for a session."""
        async with self._db_factory.session() as session:
            await session.execute(
                delete(MemorySummaryModel).where(
                    MemorySummaryModel.tenant_id == summary.tenant_id,
                    MemorySummaryModel.session_id == summary.session_id,
                ),
            )
            session.add(
                MemorySummaryModel(
                    session_id=summary.session_id,
                    tenant_id=summary.tenant_id,
                    summary=summary.summary,
                    covers_turns=summary.covers_turns,
                ),
            )

    async def get_summary(self, session_id: str, tenant_id: str) -> MemorySummary | None:
        """Retrieve the latest summary for a session."""
        async with self._db_factory.session() as session:
            stmt = (
                select(MemorySummaryModel)
                .where(
                    MemorySummaryModel.tenant_id == tenant_id,
                    MemorySummaryModel.session_id == session_id,
                )
                .order_by(MemorySummaryModel.created_at.desc())
                .limit(1)
            )
            model = (await session.execute(stmt)).scalar_one_or_none()
        if model is None:
            return None
        return MemorySummary(
            session_id=model.session_id,
            tenant_id=model.tenant_id,
            summary=model.summary,
            covers_turns=model.covers_turns,
            created_at=model.created_at,
        )

    async def delete_session(self, session_id: str, tenant_id: str) -> int:
        """Delete all long-term data for a session."""
        async with self._db_factory.session() as session:
            chunk_result = await session.execute(
                delete(MemoryChunkModel).where(
                    MemoryChunkModel.tenant_id == tenant_id,
                    MemoryChunkModel.session_id == session_id,
                ),
            )
            await session.execute(
                delete(MemorySummaryModel).where(
                    MemorySummaryModel.tenant_id == tenant_id,
                    MemorySummaryModel.session_id == session_id,
                ),
            )
        return int(chunk_result.rowcount or 0)
