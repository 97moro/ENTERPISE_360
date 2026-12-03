-- ENTERPRISE 360 V3 - staging tables for the SYNTHETIC extension files
-- imported from Project A (the "Atlas Retail Group" build).
-- These hold simulated data only. See data/data_dictionary/synthetic_extensions.md
-- and data/synthetic/PROVENANCE.md.

DROP TABLE IF EXISTS staging.syn_inventory CASCADE;
CREATE TABLE staging.syn_inventory (
    product_id          TEXT,
    seller_id           TEXT,
    month               TEXT,
    stock_on_hand_qty   TEXT,
    reorder_point_qty   TEXT,
    safety_stock_qty    TEXT,
    stock_status        TEXT
);

DROP TABLE IF EXISTS staging.syn_finance_ledger CASCADE;
CREATE TABLE staging.syn_finance_ledger (
    ledger_id   TEXT,
    order_id    TEXT,
    entry_date  TEXT,
    entry_type  TEXT,
    amount_brl  TEXT,
    currency    TEXT,
    source      TEXT
);

DROP TABLE IF EXISTS staging.syn_carrier_sla CASCADE;
CREATE TABLE staging.syn_carrier_sla (
    carrier_id          TEXT,
    carrier_name        TEXT,
    service_level       TEXT,
    destination_state   TEXT,
    promised_days_min   TEXT,
    promised_days_max   TEXT,
    cost_per_kg_brl     TEXT,
    on_time_target_pct  TEXT
);

DROP TABLE IF EXISTS staging.syn_warehouse CASCADE;
CREATE TABLE staging.syn_warehouse (
    warehouse_id                 TEXT,
    warehouse_name               TEXT,
    city                         TEXT,
    state                        TEXT,
    zip_code_prefix              TEXT,
    latitude                     TEXT,
    longitude                    TEXT,
    capacity_units               TEXT,
    operating_cost_monthly_brl   TEXT,
    opened_date                  TEXT
);
