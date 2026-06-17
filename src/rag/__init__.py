"""RAG pipeline: document ingestion, retrieval, and reranking."""

from src.rag.chunker import RecursiveTextChunker
from src.rag.fusion import reciprocal_rank_fusion
from src.rag.models import Document, ScoredChunk, SearchQuery, SearchResult
from src.rag.parser import TextDocumentParser
from src.rag.pipeline import RAGPipeline
from src.rag.pipeline_impl import DefaultRAGPipeline
from src.rag.reranker import CompositeReranker
from src.rag.retrievers import DefaultHybridRetriever, PgVectorRetriever, PostgresBM25Retriever

__all__ = [
    "RAGPipeline",
    "DefaultRAGPipeline",
    "TextDocumentParser",
    "RecursiveTextChunker",
    "PgVectorRetriever",
    "PostgresBM25Retriever",
    "DefaultHybridRetriever",
    "CompositeReranker",
    "reciprocal_rank_fusion",
    "Document",
    "ScoredChunk",
    "SearchQuery",
    "SearchResult",
]
