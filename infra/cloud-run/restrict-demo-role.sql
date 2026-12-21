-- For a NEW dedicated demo database only. Run after migrations as its owner.
-- Migrations require the existing nexusiq_readonly role. Never run against
-- your development or production database.
REVOKE SELECT ON ALL TABLES IN SCHEMA public FROM nexusiq_readonly;
GRANT USAGE ON SCHEMA public TO nexusiq_readonly;
GRANT SELECT ON product_category_translation, geolocation, customers, sellers,
    products, orders, order_items, order_payments, order_reviews,
    knowledge_documents, knowledge_chunks TO nexusiq_readonly;
ALTER ROLE nexusiq_readonly SET default_transaction_read_only = on;
ALTER ROLE nexusiq_readonly SET statement_timeout = '15s';
