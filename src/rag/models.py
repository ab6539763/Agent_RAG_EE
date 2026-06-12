"""RAG domain models."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class DocumentStatus(StrEnum):
    """Document ingestion lifecycle status."""

    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"


class Document(BaseModel):
    """A document ingested into the RAG pipeline."""

    id: UUID
    tenant_id: str
    filename: str
    content_type: str
    size_bytes: int
    status: DocumentStatus = DocumentStatus.PENDING
    chunk_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    indexed_at: datetime | None = None


class TextChunk(BaseModel):
    """A chunk of text extracted from a document."""

    id: UUID
    document_id: UUID
    tenant_id: str
    content: str
    embedding: list[float] | None = None
    chunk_index: int
    token_count: int
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="source, page, heading, etc.",
    )


class ScoredChunk(BaseModel):
    """A retrieved chunk with relevance scores."""

    chunk: TextChunk
    vector_score: float | None = None
    bm25_score: float | None = None
    rrf_score: float | None = Field(default=None, description="Reciprocal Rank Fusion score")
    rerank_score: float | None = None


class SearchQuery(BaseModel):
    """RAG search query parameters."""

    query: str
    tenant_id: str
    document_ids: list[UUID] | None = Field(
        default=None,
        description="Limit search to specific documents",
    )
    top_k: int = 5
    min_score: float = 0.0
    filters: dict[str, Any] = Field(default_factory=dict)


class SearchResult(BaseModel):
    """RAG search result with ranked chunks."""

    query: str
    chunks: list[ScoredChunk]
    total_candidates: int = 0
    duration_ms: float = 0.0
