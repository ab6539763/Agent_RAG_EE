"""RAG API request and response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from src.rag.models import DocumentStatus


class DocumentUploadRequest(BaseModel):
    """Metadata for document upload (file sent as multipart)."""

    metadata: dict[str, Any] = Field(default_factory=dict)


class DocumentResponse(BaseModel):
    """Document metadata response."""

    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    status: DocumentStatus
    chunk_count: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    created_at: datetime
    indexed_at: datetime | None = None


class SearchRequest(BaseModel):
    """RAG search request."""

    query: str = Field(min_length=1, max_length=2000)
    document_ids: list[UUID] | None = None
    top_k: int = Field(default=5, ge=1, le=50)
    min_score: float = Field(default=0.0, ge=0.0, le=1.0)
    filters: dict[str, Any] = Field(default_factory=dict)


class SearchChunkResponse(BaseModel):
    """A single search result chunk."""

    content: str
    document_id: UUID
    chunk_index: int
    score: float
    metadata: dict[str, Any] = Field(default_factory=dict)


class SearchResponse(BaseModel):
    """RAG search response."""

    query: str
    chunks: list[SearchChunkResponse]
    total_candidates: int = 0
    duration_ms: float = 0.0
