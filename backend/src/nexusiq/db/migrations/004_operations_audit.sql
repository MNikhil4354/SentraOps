-- Migration 004: Parameter-Bound Approval Gate, Operational Actions, and Append-Only Audit Log

CREATE TABLE IF NOT EXISTS approval_requests (
    approval_id TEXT PRIMARY KEY,
    investigation_id TEXT,
    thread_id TEXT,
    action_type VARCHAR(64) NOT NULL,
    target_entity TEXT NOT NULL,
    parameters JSONB NOT NULL,
    parameter_hash CHAR(64) NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    status VARCHAR(24) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected', 'executed', 'failed')),
    requested_by TEXT NOT NULL DEFAULT 'nexusiq_agent',
    approved_by TEXT,
    decision_note TEXT,
    execution_result JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_at TIMESTAMPTZ,
    executed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_approval_requests_status
    ON approval_requests (status, created_at DESC);

CREATE TABLE IF NOT EXISTS operational_actions (
    action_id TEXT PRIMARY KEY,
    approval_id TEXT NOT NULL REFERENCES approval_requests (approval_id),
    action_type VARCHAR(64) NOT NULL,
    target_entity TEXT NOT NULL,
    payload JSONB NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    audit_id BIGSERIAL PRIMARY KEY,
    actor TEXT NOT NULL,
    actor_role VARCHAR(32) NOT NULL,
    action VARCHAR(64) NOT NULL,
    resource_type VARCHAR(32) NOT NULL,
    resource_id TEXT NOT NULL,
    parameter_hash CHAR(64),
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Enforce append-only immutability on audit_logs at the database kernel level
CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only; % is prohibited', TG_OP;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;
CREATE TRIGGER trg_audit_logs_immutable
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation();

GRANT SELECT ON approval_requests, operational_actions, audit_logs TO nexusiq_readonly;
