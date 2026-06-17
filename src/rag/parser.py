"""Document parsing for RAG ingestion."""

from __future__ import annotations

from src.rag.retriever import DocumentParser


class TextDocumentParser(DocumentParser):
    """Parse plain text and markdown documents."""

    _SUPPORTED = {
        "text/plain",
        "text/markdown",
        "text/csv",
        "application/json",
    }

    async def parse(self, content: bytes, content_type: str) -> str:
        """Decode bytes to UTF-8 text."""
        if content_type not in self._SUPPORTED and not content_type.startswith("text/"):
            msg = f"Unsupported content type: {content_type}"
            raise ValueError(msg)
        return content.decode("utf-8", errors="replace")

    def supported_types(self) -> list[str]:
        """Return supported MIME types."""
        return sorted(self._SUPPORTED)
