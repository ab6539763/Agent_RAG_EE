"""Tests for text chunker."""

from __future__ import annotations

from src.core.config import Settings
from src.rag.chunker import RecursiveTextChunker


def test_chunk_text(settings: Settings) -> None:
    """Chunker should split long text into multiple chunks."""
    chunker = RecursiveTextChunker(settings)
    text = "word " * 300
    chunks = chunker.chunk(text, metadata={"tenant_id": "t1", "source": "test.txt"})
    assert len(chunks) > 1
    assert all(c.metadata["tenant_id"] == "t1" for c in chunks)


def test_empty_text(settings: Settings) -> None:
    """Empty text should produce no chunks."""
    chunker = RecursiveTextChunker(settings)
    assert chunker.chunk("   ") == []
