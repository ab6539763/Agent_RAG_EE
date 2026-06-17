"""Text chunking for RAG indexing."""

from __future__ import annotations

from uuid import uuid4

from src.core.config import Settings
from src.rag.models import TextChunk
from src.rag.retriever import TextChunker


class RecursiveTextChunker(TextChunker):
    """Split text into overlapping chunks by character window."""

    def __init__(self, settings: Settings) -> None:
        self._chunk_size = settings.rag_chunk_size
        self._overlap = settings.rag_chunk_overlap

    def chunk(self, text: str, metadata: dict[str, object] | None = None) -> list[TextChunk]:
        """Split text into chunks preserving metadata."""
        if not text.strip():
            return []

        meta = dict(metadata or {})
        chunks: list[TextChunk] = []
        start = 0
        index = 0
        text_len = len(text)

        while start < text_len:
            end = min(start + self._chunk_size, text_len)
            # try to break at paragraph or sentence boundary
            if end < text_len:
                boundary = text.rfind("\n\n", start, end)
                if boundary == -1:
                    boundary = text.rfind(". ", start, end)
                if boundary > start:
                    end = boundary + 1

            content = text[start:end].strip()
            if content:
                chunks.append(
                    TextChunk(
                        id=uuid4(),
                        document_id=uuid4(),  # placeholder, set by pipeline
                        tenant_id=str(meta.get("tenant_id", "")),
                        content=content,
                        chunk_index=index,
                        token_count=len(content.split()),
                        metadata=meta,
                    ),
                )
                index += 1

            if end >= text_len:
                break
            start = max(end - self._overlap, start + 1)

        return chunks
