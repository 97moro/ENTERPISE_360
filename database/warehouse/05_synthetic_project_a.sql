-- ENTERPRISE 360 V3 - warehouse tables built from the SYNTHETIC files imported
-- from Project A. Every table here is simulated. None of it is joined into a
-- "real" fact table as a measured value; it is only used through marts that
-- carry includes_synthetic_figures = true.

DROP TABLE IF EXISTS warehouse.fact_inventory_monthly CASCADE;
CREATE TABLE warehouse.fact_inventory_monthly AS
SELECT product_id                                   AS product_key,
       seller_id                                    AS seller_key,
       NULLIF(trim(month), '')::date                AS month,
       NULLIF(trim(stock_on_hand_qty), '')::int     AS stock_on_hand_qty,
       NULLIF(trim(reorder_point_qty), '')::int     AS reorder_point_qty,
       NULLIF(trim(safety_stock_qty), '')::int      AS safety_stock_qty,
       stock_status
FROM staging.syn_inventory;
ALTER TABLE warehouse.fact_inventory_monthly
    ADD PRIMARY KEY (product_key, seller_key, month);

DROP TABLE IF EXISTS warehouse.fact_finance_ledger CASCADE;
CREATE TABLE warehouse.fact_finance_ledger AS
SELECT NULLIF(trim(ledger_id), '')::bigint       AS ledger_id,
       order_id,
       NULLIF(trim(entry_date), '')::date        AS entry_date,
       entry_type,
       NULLIF(trim(amount_brl), '')::numeric     AS amount_brl,
       currency,
       source
FROM staging.syn_finance_ledger;
ALTER TABLE warehouse.fact_finance_ledger ADD PRIMARY KEY (ledger_id);

DROP TABLE IF EXISTS warehouse.dim_carrier_sla CASCADE;
CREATE TABLE warehouse.dim_carrier_sla AS
SELECT carrier_id, carrier_name, service_level, destination_state,
       NULLIF(trim(promised_days_min), '')::int      AS promised_days_min,
       NULLIF(trim(promised_days_max), '')::int      AS promised_days_max,
       NULLIF(trim(cost_per_kg_brl), '')::numeric    AS cost_per_kg_brl,
       NULLIF(trim(on_time_target_pct), '')::numeric AS on_time_target_pct
FROM staging.syn_carrier_sla;
ALTER TABLE warehouse.dim_carrier_sla
    ADD PRIMARY KEY (carrier_id, service_level, destination_state);

DROP TABLE IF EXISTS warehouse.dim_warehouse CASCADE;
CREATE TABLE warehouse.dim_warehouse AS
SELECT warehouse_id,
       warehouse_name,
       city,
       state,
       zip_code_prefix,
       NULLIF(trim(latitude), '')::numeric                 AS latitude,
       NULLIF(trim(longitude), '')::numeric                AS longitude,
       NULLIF(trim(capacity_units), '')::int               AS capacity_units,
       NULLIF(trim(operating_cost_monthly_brl), '')::numeric AS operating_cost_monthly_brl,
       NULLIF(trim(opened_date), '')::date                 AS opened_date
FROM staging.syn_warehouse;
ALTER TABLE warehouse.dim_warehouse ADD PRIMARY KEY (warehouse_id);

-- Register of every synthetic table in the warehouse. The Data Quality Centre
-- page and the validation report read this instead of hard-coding a list.
DROP TABLE IF EXISTS warehouse.synthetic_data_register CASCADE;
CREATE TABLE warehouse.synthetic_data_register (
    table_name      TEXT PRIMARY KEY,
    grain           TEXT NOT NULL,
    origin          TEXT NOT NULL,
    seed            TEXT,
    row_count       BIGINT,
    registered_at   TIMESTAMP NOT NULL DEFAULT now()
);

INSERT INTO warehouse.synthetic_data_register (table_name, grain, origin, seed, row_count)
SELECT 'warehouse.dim_product_cost', 'one row per product', 'Project B (V2) generator', '360360',
       count(*) FROM warehouse.dim_product_cost
UNION ALL
SELECT 'warehouse.fact_marketing_spend', 'month x channel', 'Project B (V2) generator', '360360',
       count(*) FROM warehouse.fact_marketing_spend
UNION ALL
SELECT 'warehouse.fact_returns', 'one row per returned order line', 'Project B (V2) generator', '360360',
       count(*) FROM warehouse.fact_returns
UNION ALL
SELECT 'warehouse.fact_inventory_monthly', 'product x seller x month', 'Project A (Atlas build) generator', '42',
       count(*) FROM warehouse.fact_inventory_monthly
UNION ALL
SELECT 'warehouse.fact_finance_ledger', 'one row per order x ledger entry', 'Project A (Atlas build) generator', '42',
       count(*) FROM warehouse.fact_finance_ledger
UNION ALL
SELECT 'warehouse.dim_carrier_sla', 'carrier x service level x state', 'Project A (Atlas build) generator', '42',
       count(*) FROM warehouse.dim_carrier_sla
UNION ALL
SELECT 'warehouse.dim_warehouse', 'one row per distribution hub', 'Project A (Atlas build) generator', '42',
       count(*) FROM warehouse.dim_warehouse;
