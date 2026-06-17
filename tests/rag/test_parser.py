"""Tests for document parser."""

from __future__ import annotations

import pytest

from src.rag.parser import TextDocumentParser


@pytest.mark.asyncio
async def test_parse_plain_text() -> None:
    """Parser should decode UTF-8 text."""
    parser = TextDocumentParser()
    text = await parser.parse(b"Hello, world!", "text/plain")
    assert text == "Hello, world!"


@pytest.mark.asyncio
async def test_unsupported_type() -> None:
    """Unsupported MIME types should raise."""
    parser = TextDocumentParser()
    with pytest.raises(ValueError):
        await parser.parse(b"data", "application/pdf")
