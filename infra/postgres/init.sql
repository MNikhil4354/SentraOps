-- Enable pgvector extension for semantic embeddings
CREATE EXTENSION IF NOT EXISTS vector;

-- Create a dedicated least-privilege read-only role for analytical SQL & MCP tools
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'nexusiq_readonly') THEN
        CREATE ROLE nexusiq_readonly WITH LOGIN PASSWORD 'nexusiq_ro_dev_password';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE nexusiq TO nexusiq_readonly;
GRANT USAGE ON SCHEMA public TO nexusiq_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO nexusiq_readonly;

-- Ensure future tables created by nexusiq_admin are readable by nexusiq_readonly
ALTER DEFAULT PRIVILEGES FOR ROLE nexusiq_admin IN SCHEMA public
    GRANT SELECT ON TABLES TO nexusiq_readonly;
