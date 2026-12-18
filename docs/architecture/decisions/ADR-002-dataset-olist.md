# ADR-002: Enterprise Dataset — Real-World Olist Dataset

**Status:** Accepted  
**Date:** 2026-12-12

## Context
SentraOps requires realistic relational business data (orders, customers, products, sellers, payments, fulfillment timestamps) paired with unstructured text to demonstrate cross-system investigation, anomaly detection, hybrid RAG, and predictive modeling.

## Requirements
- Normalized multi-table relational integrity (1-to-many orders, items, payments, reviews)
- Real-world operational anomalies (late deliveries, carrier vs. seller delays, regional disparities)
- Unstructured customer text tied directly to transaction IDs for RAG correlation
- Realistic scale (~100k orders) manageable locally on PostgreSQL

## Options Considered
1. **Olist Brazilian E-Commerce Public Dataset** (+ small explicit SLA/SOP policy docs)
2. **DataCo Smart Supply Chain Dataset**
3. **Fully Synthetic Dataset (NovaRetail)**

## Comparison
- **Olist:** 9 real normalized CSV tables (~99,441 orders, 2016–2018), real seller/carrier timestamps, real customer review scores and free-text comments (`review_comment_message`) linked by `order_id`. Requires an `AS_OF_DATE` anchor and external SOP policy markdowns for policy-violation checks.
- **DataCo:** ~180k rows in English with profit/discount fields, but arrives as a single flat denormalized table and contains zero unstructured text for RAG.
- **Synthetic:** Easy to plant anomalies, but lacks realistic noise, skew, and real-world credibility.

## Decision
Select the **Olist Brazilian E-Commerce Public Dataset** as the core relational + review corpus, paired with a small, clearly labeled set of operational SLA/SOP policy Markdown documents and a configurable `OLIST_AS_OF_DATE` (`2018-08-31`).

## Reason
Olist provides authentic multi-table joins and links quantitative logistics/revenue metrics directly to real qualitative customer complaints on the exact same `order_id`.

## Trade-offs
- Review comments are in Portuguese (handled natively by Gemini / multilingual embeddings or optional translation during ingestion).
- Historical date range (2016–2018) requires relative-date anchoring (`OLIST_AS_OF_DATE`) for "this month" queries.
- No native warehouse stock-level ledger; inventory scenarios focus on fulfillment lead-time and seller capacity bottlenecks.

## Revisit Conditions
Revisit or supplement if an English-only live operational dataset or real inventory movement ledger becomes available.
