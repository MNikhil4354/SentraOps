-- Migration 005: Analytical & ML Performance Indexes

CREATE INDEX IF NOT EXISTS idx_orders_status_purchase_ts
    ON orders (order_purchase_timestamp, order_status);

CREATE INDEX IF NOT EXISTS idx_orders_delivered_customer_ts
    ON orders (order_purchase_timestamp, customer_id)
    WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_order_items_order_covering
    ON order_items (order_id) INCLUDE (price, freight_value);
