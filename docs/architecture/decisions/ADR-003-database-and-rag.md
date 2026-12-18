# ADR-003: Single-Database Architecture (PostgreSQL + pgvector + FTS) & Postponing Redis

**Status:** Accepted  
**Date:** 2026-12-12

## Context
SentraOps needs ACID storage for relational business records, semantic + keyword search for documents/reviews, durable LangGraph checkpoints, and append-only audit logs—without premature infrastructure sprawl.

## Requirements
- Relational SQL joins and aggregations across ~100k+ records
- Hybrid RAG combining exact keyword/ID matching and semantic similarity
- Multi-tenant isolation capability (Row-Level Security)
- Minimal operational complexity for local development and Cloud SQL deployment

## Options Considered
1. **PostgreSQL 16 + `pgvector` + native FTS (`tsvector`/GIN) with RRF** (without Redis initially)
2. **PostgreSQL + Dedicated Vector DB (Qdrant/Pinecone) + Redis**

## Comparison
- **Unified PostgreSQL:** Single ACID database for structured data, vector embeddings, FTS, LangGraph checkpoints, and audit logs. Eliminates cross-database sync bugs and supports native RLS filtering on vector queries.
- **Separate Vector DB + Redis:** Better raw vector throughput at >10M chunks and sub-millisecond distributed caching, but introduces network hops, dual-write consistency risks, and extra containers before any scale bottleneck exists.

## Decision
Use **PostgreSQL 16 with `pgvector` and native Full-Text Search (RRF)** as the unified persistence and retrieval layer. **Postpone Redis** until multi-instance horizontal scaling requires distributed rate limiting or SSE pub/sub.

## Reason
At ~100k–1M rows/chunks, PostgreSQL HNSW + GIN indexes deliver sub-50ms hybrid retrieval with transactional guarantees and drastically simpler operations.

## Trade-offs
- HNSW vector indexes consume PostgreSQL RAM; very large vector corpora (>5M–10M chunks) eventually warrant offloading to Qdrant or read replicas.
- In-process memory/FastAPI `BackgroundTasks` suffice only for single-instance MVP execution.

## Revisit Conditions
Introduce **Redis** when deploying multiple Cloud Run instances requiring shared rate limits or distributed task queues (Cloud Tasks / ARQ). Introduce **Qdrant** if embedded document chunks exceed ~5M rows.
