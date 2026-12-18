"""Ingest Enterprise SOP policies and real Olist customer reviews into PostgreSQL RAG store."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import psycopg
from pgvector.psycopg import register_vector

from nexusiq.config import PROJECT_ROOT, Settings, get_settings
from nexusiq.rag.chunking import chunk_markdown
from nexusiq.rag.embeddings import EmbeddingProvider, get_embedding_provider

POLICIES_DIR = PROJECT_ROOT / "data" / "policies"


def _upsert_documents_and_chunks(
    conn: psycopg.Connection[Any],
    docs: list[tuple[str, str, str, str, dict[str, Any]]],
    chunks: list[tuple[str, str, int, str, dict[str, Any], list[float]]],
) -> None:
    with conn.cursor() as cur:
        for doc_id, source_type, title, language, metadata in docs:
            cur.execute(
                """
                INSERT INTO knowledge_documents (doc_id, source_type, title, language, metadata)
                VALUES (%s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (doc_id) DO UPDATE SET
                    source_type = EXCLUDED.source_type,
                    title = EXCLUDED.title,
                    language = EXCLUDED.language,
                    metadata = EXCLUDED.metadata
                """,
                (doc_id, source_type, title, language, json.dumps(metadata)),
            )

        for chunk_id, doc_id, chunk_index, content, metadata, embedding in chunks:
            cur.execute(
                """
                INSERT INTO knowledge_chunks (
                    chunk_id, doc_id, chunk_index, content, metadata, embedding
                )
                VALUES (%s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (chunk_id) DO UPDATE SET
                    content = EXCLUDED.content,
                    metadata = EXCLUDED.metadata,
                    embedding = EXCLUDED.embedding
                """,
                (chunk_id, doc_id, chunk_index, content, json.dumps(metadata), embedding),
            )


def ingest_policies(
    settings: Settings,
    embedder: EmbeddingProvider,
    policies_dir: Path = POLICIES_DIR,
) -> int:
    """Ingest Markdown SOP/SLA policy files into knowledge_documents and knowledge_chunks."""
    md_files = sorted(policies_dir.glob("*.md"))
    if not md_files:
        return 0

    docs: list[tuple[str, str, str, str, dict[str, Any]]] = []
    pending_chunks: list[tuple[str, str, int, str, dict[str, Any]]] = []

    for path in md_files:
        text = path.read_text(encoding="utf-8")
        first_line = text.splitlines()[0].lstrip("# ").strip() if text else path.stem
        doc_id = f"policy:{path.stem}"
        meta = {"filename": path.name, "policy_code": path.stem.split("-")[0:3]}
        docs.append((doc_id, "policy_sop", first_line, "en", meta))

        for idx, chunk_text in enumerate(chunk_markdown(text)):
            chunk_id = f"{doc_id}#c{idx}"
            pending_chunks.append(
                (chunk_id, doc_id, idx, chunk_text, {"source_type": "policy_sop", **meta})
            )

    vectors = embedder.embed_passages([c[3] for c in pending_chunks])
    chunk_rows = [
        (cid, did, idx, content, meta, vec)
        for (cid, did, idx, content, meta), vec in zip(pending_chunks, vectors, strict=True)
    ]

    with psycopg.connect(settings.database_dsn) as conn:
        register_vector(conn)
        _upsert_documents_and_chunks(conn, docs, chunk_rows)
        conn.commit()

    return len(chunk_rows)


def ingest_olist_reviews(
    settings: Settings,
    embedder: EmbeddingProvider,
    review_limit: int = 1500,
    batch_size: int = 128,
) -> int:
    """Ingest real Olist customer review narratives enriched with order/category metadata."""
    fetch_sql = """
        SELECT DISTINCT ON (r.review_id, r.order_id)
            r.review_id,
            r.order_id,
            r.review_score,
            COALESCE(r.review_comment_title, '') AS comment_title,
            TRIM(r.review_comment_message) AS comment_message,
            c.customer_state,
            TO_CHAR(DATE_TRUNC('month', o.order_purchase_timestamp), 'YYYY-MM') AS purchase_month,
            COALESCE(
                pct.product_category_name_english,
                p.product_category_name,
                'uncategorized'
            ) AS category,
            CASE
                WHEN o.order_status = 'delivered'
                     AND o.order_delivered_customer_date > o.order_estimated_delivery_date
                THEN true ELSE false
            END AS is_late
        FROM order_reviews r
        JOIN orders o ON r.order_id = o.order_id
        JOIN customers c ON o.customer_id = c.customer_id
        LEFT JOIN order_items oi ON o.order_id = oi.order_id AND oi.order_item_id = 1
        LEFT JOIN products p ON oi.product_id = p.product_id
        LEFT JOIN product_category_translation pct
            ON p.product_category_name = pct.product_category_name
        WHERE r.review_comment_message IS NOT NULL
          AND LENGTH(TRIM(r.review_comment_message)) >= 20
          AND o.order_purchase_timestamp >= '2018-01-01'
        ORDER BY r.review_id, r.order_id, o.order_purchase_timestamp DESC
        LIMIT %s
    """

    with psycopg.connect(settings.database_dsn) as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            cur.execute(fetch_sql, (review_limit,))
            rows = cur.fetchall()

        total_inserted = 0
        for start in range(0, len(rows), batch_size):
            batch = rows[start : start + batch_size]
            docs: list[tuple[str, str, str, str, dict[str, Any]]] = []
            pending_chunks: list[tuple[str, str, int, str, dict[str, Any]]] = []

            for (
                review_id,
                order_id,
                score,
                title,
                message,
                state,
                month,
                category,
                is_late,
            ) in batch:
                doc_id = f"review:{review_id}:{order_id}"
                clean_title = f"{title.strip()} - " if title.strip() else ""
                full_text = (
                    f"[Order {order_id} | Score {score}/5 | State {state} | "
                    f"Category {category} | Late={is_late} | Month {month}] "
                    f"{clean_title}{message}"
                )
                meta = {
                    "source_type": "olist_review",
                    "order_id": order_id,
                    "review_score": int(score),
                    "customer_state": state,
                    "purchase_month": month,
                    "category": category,
                    "is_late": bool(is_late),
                }
                docs.append((doc_id, "olist_review", f"Review {review_id}", "pt", meta))
                pending_chunks.append((f"{doc_id}#c0", doc_id, 0, full_text, meta))

            vectors = embedder.embed_passages([c[3] for c in pending_chunks])
            chunk_rows = [
                (cid, did, idx, content, meta, vec)
                for (cid, did, idx, content, meta), vec in zip(pending_chunks, vectors, strict=True)
            ]
            _upsert_documents_and_chunks(conn, docs, chunk_rows)
            conn.commit()
            total_inserted += len(chunk_rows)

    return total_inserted


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest RAG policies and Olist reviews.")
    parser.add_argument("--review-limit", type=int, default=1500)
    args = parser.parse_args()

    settings = get_settings()
    embedder = get_embedding_provider()
    policy_count = ingest_policies(settings, embedder)
    review_count = ingest_olist_reviews(settings, embedder, review_limit=args.review_limit)
    print(f"Ingested {policy_count} policy chunks and {review_count} Olist review chunks.")


if __name__ == "__main__":
    main()
