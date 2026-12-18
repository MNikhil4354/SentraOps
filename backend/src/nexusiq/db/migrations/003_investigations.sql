-- Migration 003: Investigation History & Decision Ledger

CREATE TABLE IF NOT EXISTS investigations (
    investigation_id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL DEFAULT 'olist_default',
    question TEXT NOT NULL,
    question_type VARCHAR(64) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'completed',
    plan JSONB NOT NULL DEFAULT '{}'::jsonb,
    analytics_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    report JSONB NOT NULL DEFAULT '{}'::jsonb,
    trace_steps JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_investigations_tenant_created
    ON investigations (tenant_id, created_at DESC);

GRANT SELECT ON investigations TO nexusiq_readonly;
