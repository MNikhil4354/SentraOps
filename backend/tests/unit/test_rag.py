"""Unit tests for Hybrid RAG chunking, RRF scoring, and query guards."""

from unittest.mock import MagicMock

from nexusiq.config import Settings
from nexusiq.rag.chunking import chunk_markdown
from nexusiq.rag.retriever import compute_rrf_score, hybrid_search


def test_chunk_markdown_splits_headings_and_large_sections() -> None:
    """Markdown chunker preserves heading sections and windows long sections."""
    doc = "# Title\n\n## Section A\nShort text.\n\n## Section B\n" + ("word " * 200)
    chunks = chunk_markdown(doc, max_chars=250, overlap=50)
    assert len(chunks) >= 3
    assert any("Short text." in c for c in chunks)


def test_compute_rrf_score_rewards_dual_rank_matches() -> None:
    """Items appearing in both semantic and keyword lists outscore single-list hits."""
    dual = compute_rrf_score(vector_rank=2, fts_rank=3, k=60)
    vec_only = compute_rrf_score(vector_rank=1, fts_rank=None, k=60)
    assert dual > vec_only


def test_hybrid_search_returns_empty_for_blank_query() -> None:
    """Blank query short-circuits without embedding or database access."""
    fake_embedder = MagicMock()
    settings = Settings()
    assert hybrid_search(settings, fake_embedder, "   ") == []
    fake_embedder.embed_query.assert_not_called()
