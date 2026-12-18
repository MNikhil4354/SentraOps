"""Hybrid RAG retriever combining pgvector cosine search and PostgreSQL FTS via RRF."""

from __future__ import annotations

from typing import Any

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from nexusiq.config import Settings
from nexusiq.rag.embeddings import EmbeddingProvider


def compute_rrf_score(
    vector_rank: int | None,
    fts_rank: int | None,
    k: int = 60,
) -> float:
    """Compute Reciprocal Rank Fusion score from optional semantic and lexical ranks."""
    score = 0.0
    if vector_rank is not None:
        score += 1.0 / (k + vector_rank)
    if fts_rank is not None:
        score += 1.0 / (k + fts_rank)
    return score


def hybrid_search(
    settings: Settings,
    embedder: EmbeddingProvider,
    query: str,
    *,
    top_k: int = 5,
    source_type: str | None = None,
    customer_state: str | None = None,
    max_review_score: int | None = None,
    rrf_k: int = 60,
    candidate_pool: int = 30,
) -> list[dict[str, Any]]:
    """Execute hybrid vector + full-text RRF search using nexusiq_readonly."""
    cleaned_query = query.strip()
    if not cleaned_query:
        return []

    query_vec = embedder.embed_query(cleaned_query)

    # Build safe parameterized metadata filter clauses
    where_clauses: list[str] = []
    filter_params: list[Any] = []

    if source_type is not None:
        where_clauses.append("kd.source_type = %s")
        filter_params.append(source_type)
    if customer_state is not None:
        where_clauses.append("kc.metadata->>'customer_state' = %s")
        filter_params.append(customer_state.upper())
    if max_review_score is not None:
        where_clauses.append("(kc.metadata->>'review_score')::int <= %s")
        filter_params.append(int(max_review_score))

    filter_sql = ("AND " + " AND ".join(where_clauses)) if where_clauses else ""

    sql = f"""
        WITH filtered AS (
            SELECT
                kc.chunk_id,
                kc.doc_id,
                kd.source_type,
                kd.title,
                kd.language,
                kc.content,
                kc.metadata,
                kc.embedding,
                kc.tsv
            FROM knowledge_chunks kc
            JOIN knowledge_documents kd ON kc.doc_id = kd.doc_id
            WHERE 1=1 {filter_sql}
        ),
        semantic_search AS (
            SELECT
                chunk_id,
                ROW_NUMBER() OVER (ORDER BY embedding <=> %s::vector) AS vec_rank
            FROM filtered
            ORDER BY embedding <=> %s::vector
            LIMIT %s
        ),
        keyword_search AS (
            SELECT
                chunk_id,
                ROW_NUMBER() OVER (
                    ORDER BY ts_rank_cd(tsv, plainto_tsquery('simple', %s)) DESC
                ) AS fts_rank
            FROM filtered
            WHERE tsv @@ plainto_tsquery('simple', %s)
            ORDER BY ts_rank_cd(tsv, plainto_tsquery('simple', %s)) DESC
            LIMIT %s
        )
        SELECT
            f.chunk_id,
            f.doc_id,
            f.source_type,
            f.title,
            f.language,
            f.content,
            f.metadata,
            s.vec_rank,
            k.fts_rank,
            ROUND(
                (
                    COALESCE(1.0 / (%s + s.vec_rank), 0.0)
                    + COALESCE(1.0 / (%s + k.fts_rank), 0.0)
                )::numeric,
                6
            ) AS rrf_score
        FROM semantic_search s
        FULL OUTER JOIN keyword_search k ON s.chunk_id = k.chunk_id
        JOIN filtered f ON f.chunk_id = COALESCE(s.chunk_id, k.chunk_id)
        ORDER BY rrf_score DESC
        LIMIT %s
    """

    params: list[Any] = [
        *filter_params,
        query_vec,
        query_vec,
        candidate_pool,
        cleaned_query,
        cleaned_query,
        cleaned_query,
        candidate_pool,
        rrf_k,
        rrf_k,
        max(1, min(top_k, 20)),
    ]

    with psycopg.connect(settings.readonly_database_dsn, row_factory=dict_row) as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("SET LOCAL statement_timeout = 5000")
            cur.execute(sql, params)
            rows = cur.fetchall()

    results: list[dict[str, Any]] = []
    for row in rows:
        results.append(
            {
                "chunk_id": row["chunk_id"],
                "doc_id": row["doc_id"],
                "source_type": row["source_type"],
                "title": row["title"],
                "language": row["language"],
                "rrf_score": float(row["rrf_score"]),
                "vector_rank": int(row["vec_rank"]) if row["vec_rank"] is not None else None,
                "fts_rank": int(row["fts_rank"]) if row["fts_rank"] is not None else None,
                "metadata": row["metadata"],
                "content": row["content"],
            }
        )
    return results
