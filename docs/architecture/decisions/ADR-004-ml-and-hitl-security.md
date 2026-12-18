# ADR-004: Interpretable Pre-Shipment ML & Parameter-Bound HITL Approval Gate

**Status:** Accepted  
**Date:** 2026-12-12

## Context
SentraOps needs predictive risk scoring (identifying late deliveries and operational anomalies before complaints occur) and safe autonomous execution (issuing seller SLA warnings or carrier escalations without giving an LLM unchecked write authority).

## Requirements
- Out-of-time evaluation with zero target leakage
- Explainable predictions (feature drivers visible to operators)
- Deterministic RBAC enforcement independent of LLM prompts
- Cryptographic binding between what a human approves and what executes
- Idempotent execution and tamper-evident audit logging

## Options Considered
1. **ML:** `LogisticRegression` + `IsolationForest` (Scikit-learn) vs. Deep Neural Networks / XGBoost
2. **Approval Gate:** Canonical SHA-256 parameter hash + DB trigger audit log vs. simple boolean `approved=true` flag

## Decision
- Use **`LogisticRegression` (`StandardScaler` + `OneHotEncoder`)** with pre-shipment features and an out-of-time holdout (`2018-07`–`2018-08`), paired with **`IsolationForest`** on daily aggregates.
- Enforce **SHA-256 canonical parameter hashing** on `approval_requests`, backend header RBAC (`ops_manager` / `admin`), idempotent `olist-ops` MCP writes, and a PostgreSQL `BEFORE UPDATE OR DELETE` trigger on `audit_logs`.

## Reason
LogisticRegression provides calibrated probabilities and direct log-odds feature attribution with minimal container size (~8 MB wheel), while SHA-256 parameter binding prevents parameter-tampering between approval and execution.

## Trade-offs
- Linear models cannot capture high-order non-linear route interactions as well as gradient boosted trees (LightGBM can replace the estimator inside `Pipeline` later without changing the API).

## Revisit Conditions
Upgrade estimator to LightGBM/XGBoost if non-linear interaction lift improves out-of-time PR-AUC significantly; upgrade RBAC headers to OAuth 2.0 / OIDC JWT claims in multi-tenant production.
