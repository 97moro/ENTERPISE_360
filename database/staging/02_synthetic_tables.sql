-- ENTERPRISE 360 - staging tables for the SYNTHETIC extension files
-- These hold simulated data only. See data/data_dictionary/synthetic_extensions.md
DROP TABLE IF EXISTS staging.syn_product_cost CASCADE;
CREATE TABLE staging.syn_product_cost (
    product_key  TEXT, category_en TEXT, median_price TEXT, unit_cost TEXT, gross_margin TEXT
);

DROP TABLE IF EXISTS staging.syn_marketing_spend CASCADE;
CREATE TABLE staging.syn_marketing_spend (
    month TEXT, channel TEXT, spend TEXT, impressions TEXT, clicks TEXT, avg_cpc TEXT
);

DROP TABLE IF EXISTS staging.syn_returns CASCADE;
CREATE TABLE staging.syn_returns (
    return_id TEXT, order_id TEXT, order_item_id TEXT, product_key TEXT,
    return_date TEXT, reason TEXT, refund_amount TEXT, status TEXT
);
