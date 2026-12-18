-- Run once as postgres owner in the dedicated, data-API-disabled Supabase demo.
-- Both roles must already exist. Run after the normal migrations and
-- restrict-demo-role.sql. Do not run against another populated project.
BEGIN;
GRANT CONNECT ON DATABASE postgres TO nexusiq_readonly, sentraops_app;
GRANT USAGE ON SCHEMA public, extensions TO nexusiq_readonly, sentraops_app;
ALTER ROLE nexusiq_readonly SET search_path TO public, extensions;
ALTER ROLE sentraops_app SET search_path TO public, extensions;

-- The runtime needs to create its own LangGraph checkpoint tables.
GRANT CREATE ON SCHEMA public TO sentraops_app;
GRANT SELECT ON product_category_translation, geolocation, customers, sellers,
    products, orders, order_items, order_payments, order_reviews,
    knowledge_documents, knowledge_chunks, approval_requests, audit_logs
    TO sentraops_app;
GRANT SELECT, INSERT ON investigations TO sentraops_app;

-- Never expose application tables through anonymous or authenticated Data API roles.
REVOKE ALL ON product_category_translation, geolocation, customers, sellers,
    products, orders, order_items, order_payments, order_reviews,
    knowledge_documents, knowledge_chunks, investigations, approval_requests,
    operational_actions, audit_logs, schema_migrations FROM anon, authenticated;
COMMIT;
