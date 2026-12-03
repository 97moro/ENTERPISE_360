-- ENTERPRISE 360 - indexes for the analytical query patterns
CREATE INDEX IF NOT EXISTS idx_orders_date       ON warehouse.fact_orders (date_key);
CREATE INDEX IF NOT EXISTS idx_orders_customer   ON warehouse.fact_orders (customer_key);
CREATE INDEX IF NOT EXISTS idx_orders_state      ON warehouse.fact_orders (customer_state);
CREATE INDEX IF NOT EXISTS idx_orders_late       ON warehouse.fact_orders (is_late);
CREATE INDEX IF NOT EXISTS idx_items_product     ON warehouse.fact_order_items (product_key);
CREATE INDEX IF NOT EXISTS idx_items_seller      ON warehouse.fact_order_items (seller_key);
CREATE INDEX IF NOT EXISTS idx_items_date        ON warehouse.fact_order_items (date_key);
CREATE INDEX IF NOT EXISTS idx_items_order       ON warehouse.fact_order_items (order_id);
CREATE INDEX IF NOT EXISTS idx_items_category    ON warehouse.fact_order_items (category_en);
CREATE INDEX IF NOT EXISTS idx_payments_order    ON warehouse.fact_payments (order_id);
CREATE INDEX IF NOT EXISTS idx_reviews_order     ON warehouse.fact_reviews (order_id);
CREATE INDEX IF NOT EXISTS idx_geo_state         ON warehouse.dim_geo (state);
CREATE INDEX IF NOT EXISTS idx_products_category ON warehouse.dim_product (category_en);

ANALYZE warehouse.fact_orders;
ANALYZE warehouse.fact_order_items;
ANALYZE warehouse.dim_product;
ANALYZE warehouse.dim_customer;
ANALYZE warehouse.dim_geo;
