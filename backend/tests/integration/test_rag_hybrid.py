"""Integration tests for Hybrid RAG retrieval (pgvector + FTS RRF) and MCP tool."""

import pytest

from nexusiq.config import get_settings
from nexusiq.mcp_clients.manager import OlistMCPClientManager
from nexusiq.rag.embeddings import get_embedding_provider
from nexusiq.rag.retriever import hybrid_search


def test_hybrid_search_retrieves_exact_policy_code() -> None:
    """Exact policy ID lookup succeeds via FTS + vector fusion."""
    settings = get_settings()
    embedder = get_embedding_provider()

    hits = hybrid_search(
        settings,
        embedder,
        "POL-SLA-01 carrier handoff 48 hours",
        top_k=3,
        source_type="policy_sop",
    )
    assert len(hits) >= 1
    assert any("POL-SLA-01" in h["doc_id"] or "POL-SLA-01" in h["content"] for h in hits)


def test_hybrid_search_retrieves_portuguese_reviews_with_english_query() -> None:
    """Cross-lingual multilingual-e5 finds Portuguese late delivery reviews from English query."""
    settings = get_settings()
    embedder = get_embedding_provider()

    hits = hybrid_search(
        settings,
        embedder,
        "late delivery customer angry product never arrived",
        top_k=5,
        source_type="olist_review",
        max_review_score=2,
    )
    assert len(hits) >= 1
    assert all(h["metadata"]["review_score"] <= 2 for h in hits)


@pytest.mark.anyio
async def test_mcp_exposes_and_calls_search_enterprise_knowledge() -> None:
    """olist-intel MCP exposes search_enterprise_knowledge and returns cited chunks."""
    settings = get_settings()
    manager = OlistMCPClientManager(settings)

    tools = await manager.list_tools()
    assert any(t["name"] == "search_enterprise_knowledge" for t in tools)

    res = await manager.call_tool(
        "search_enterprise_knowledge",
        {"query": "POL-REV-04 AOV mix effect", "top_k": 2, "source_type": "policy_sop"},
    )
    assert res["count"] >= 1
    assert res["hits"][0]["chunk_id"]
