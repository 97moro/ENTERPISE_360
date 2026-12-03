-- ENTERPRISE 360 - warehouse tables built from the SYNTHETIC files.
-- Every table here is simulated; it is never mixed into a "real" fact table.
DROP TABLE IF EXISTS warehouse.dim_product_cost CASCADE;
CREATE TABLE warehouse.dim_product_cost AS
SELECT product_key,
       category_en,
       NULLIF(trim(median_price), '')::numeric AS median_price,
       NULLIF(trim(unit_cost), '')::numeric    AS unit_cost,
       NULLIF(trim(gross_margin), '')::numeric AS gross_margin
FROM staging.syn_product_cost;
ALTER TABLE warehouse.dim_product_cost ADD PRIMARY KEY (product_key);

DROP TABLE IF EXISTS warehouse.fact_marketing_spend CASCADE;
CREATE TABLE warehouse.fact_marketing_spend AS
SELECT NULLIF(trim(month), '')::date AS month,
       channel,
       NULLIF(trim(spend), '')::numeric       AS spend,
       NULLIF(trim(impressions), '')::bigint  AS impressions,
       NULLIF(trim(clicks), '')::bigint       AS clicks,
       NULLIF(trim(avg_cpc), '')::numeric     AS avg_cpc
FROM staging.syn_marketing_spend;

DROP TABLE IF EXISTS warehouse.fact_returns CASCADE;
CREATE TABLE warehouse.fact_returns AS
SELECT return_id, order_id,
       NULLIF(trim(order_item_id), '')::int AS order_item_id,
       product_key,
       NULLIF(trim(return_date), '')::date  AS return_date,
       reason,
       NULLIF(trim(refund_amount), '')::numeric AS refund_amount,
       status
FROM staging.syn_returns;
ALTER TABLE warehouse.fact_returns ADD PRIMARY KEY (return_id);
