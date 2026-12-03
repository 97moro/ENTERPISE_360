-- ENTERPRISE 360 V3 - intelligence marts added by the V3 integration
--
-- Sources of truth:
--   real      : warehouse.fact_orders, fact_order_items, dim_product, dim_date
--   synthetic : warehouse.fact_finance_ledger, fact_inventory_monthly,
--               dim_carrier_sla, dim_warehouse, dim_product_cost,
--               fact_marketing_spend, fact_returns
-- Every mart below that touches a synthetic table carries
-- includes_synthetic_figures = true.

-- ---------------------------------------------------------------------------
-- 1. Financial P&L from the imported ledger (SYNTHETIC cost lines)
--    The ledger holds one row per order x entry type. Revenue entries equal
--    the real sum(price) of the delivered order, so the revenue line is real;
--    every cost line is synthetic.
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS marts.mart_financial_pnl CASCADE;
CREATE TABLE marts.mart_financial_pnl AS
WITH led AS (
    SELECT date_trunc('month', entry_date)::date AS month,
           round(sum(CASE WHEN entry_type = 'revenue'        THEN amount_brl END), 2) AS revenue,
           round(-sum(CASE WHEN entry_type = 'cogs'           THEN amount_brl END), 2) AS cogs,
           round(-sum(CASE WHEN entry_type = 'shipping_cost'  THEN amount_brl END), 2) AS shipping_cost,
           round(-sum(CASE WHEN entry_type = 'marketplace_fee' THEN amount_brl END), 2) AS marketplace_fee,
           round(-sum(CASE WHEN entry_type = 'tax'            THEN amount_brl END), 2) AS tax,
           round(-sum(CASE WHEN entry_type = 'refund'         THEN amount_brl END), 2) AS refunds,
           count(*) FILTER (WHERE entry_type = 'refund')                        AS refund_rows,
           count(*) FILTER (WHERE entry_type = 'refund' AND amount_brl IS NULL)  AS refund_rows_without_amount
    FROM warehouse.fact_finance_ledger
    GROUP BY 1
),
opex AS (
    SELECT round(sum(operating_cost_monthly_brl), 2) AS warehouse_opex
    FROM warehouse.dim_warehouse
)
SELECT to_char(led.month, 'YYYY-MM') AS year_month,
       led.month,
       led.revenue,
       led.cogs,
       round(led.revenue - led.cogs, 2)                                     AS gross_profit,
       round(100.0 * (led.revenue - led.cogs) / nullif(led.revenue, 0), 2)  AS gross_margin_pct,
       led.shipping_cost,
       led.marketplace_fee,
       led.tax,
       led.refunds,
       led.refund_rows,
       led.refund_rows_without_amount,
       -- Memo only: the six synthetic hubs are a what-if overlay. Olist is a
       -- marketplace whose sellers fulfil their own orders, so charging hub
       -- operating cost against this P&L would invent a cost structure the
       -- business does not have. It is shown, never subtracted.
       opex.warehouse_opex                                                  AS warehouse_opex_monthly_synthetic,
       round(led.revenue - led.cogs - led.shipping_cost - led.marketplace_fee
             - led.tax - led.refunds, 2)                                    AS operating_profit,
       round(100.0 * (led.revenue - led.cogs - led.shipping_cost - led.marketplace_fee
             - led.tax - led.refunds) / nullif(led.revenue, 0), 2)          AS operating_margin_pct,
       round(led.revenue - led.cogs, 2)                                     AS gross_profit_check,
       true AS includes_synthetic_figures,
       'cost lines are synthetic; revenue equals real delivered order value' AS synthetic_note
FROM led
CROSS JOIN opex
WHERE led.revenue IS NOT NULL
ORDER BY led.month;

-- ---------------------------------------------------------------------------
-- 2. Inventory health by month and category (SYNTHETIC stock, REAL demand)
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS marts.mart_inventory_health CASCADE;
CREATE TABLE marts.mart_inventory_health AS
WITH stock AS (
    SELECT inv.month,
           coalesce(p.category_en, 'uncategorised') AS category_en,
           count(*)                                  AS product_months,
           sum(inv.stock_on_hand_qty)                AS units_on_hand,
           count(*) FILTER (WHERE inv.stock_status = 'out_of_stock') AS out_of_stock_rows,
           count(*) FILTER (WHERE inv.stock_status = 'low_stock')    AS low_stock_rows,
           count(*) FILTER (WHERE inv.stock_on_hand_qty <= inv.reorder_point_qty) AS at_or_below_reorder
    FROM warehouse.fact_inventory_monthly inv
    LEFT JOIN warehouse.dim_product p ON p.product_key = inv.product_key
    GROUP BY 1, 2
),
demand AS (
    SELECT date_trunc('month', i.date_key)::date AS month,
           coalesce(i.category_en, 'uncategorised') AS category_en,
           sum(i.price)                              AS revenue,
           count(*)                                  AS units_sold
    FROM warehouse.fact_order_items i
    GROUP BY 1, 2
)
SELECT to_char(s.month, 'YYYY-MM')  AS year_month,
       s.month,
       s.category_en,
       s.product_months,
       s.units_on_hand,
       s.out_of_stock_rows,
       s.low_stock_rows,
       s.at_or_below_reorder,
       round(100.0 * s.out_of_stock_rows / nullif(s.product_months, 0), 2) AS out_of_stock_pct,
       round(100.0 * s.at_or_below_reorder / nullif(s.product_months, 0), 2) AS below_reorder_pct,
       coalesce(d.units_sold, 0)                                           AS units_sold,
       coalesce(d.revenue, 0)                                              AS revenue,
       CASE WHEN coalesce(d.units_sold, 0) = 0 THEN NULL
            ELSE round(s.units_on_hand::numeric / d.units_sold, 2) END     AS months_of_cover,
       true AS includes_synthetic_figures
FROM stock s
LEFT JOIN demand d ON d.month = s.month AND d.category_en = s.category_en
ORDER BY s.month, s.category_en;

-- ---------------------------------------------------------------------------
-- 3. Carrier terms vs real delivery outcomes (SYNTHETIC carrier terms)
--    Olist has no carrier field, so no order can be attributed to a carrier.
--    This mart compares each carrier's promise for a state with the REAL
--    delivery outcome in that state: a what-if, not a carrier scorecard.
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS marts.mart_carrier_performance CASCADE;
CREATE TABLE marts.mart_carrier_performance AS
WITH actual AS (
    SELECT customer_state AS destination_state,
           count(*)                                                        AS delivered_orders,
           round(avg(delivery_days), 2)                                    AS avg_delivery_days,
           round(100.0 * count(*) FILTER (WHERE NOT is_late) / nullif(count(*), 0), 2) AS on_time_pct,
           round(avg(days_vs_estimate), 2)                                 AS avg_days_vs_estimate
    FROM warehouse.fact_orders
    WHERE delivered_ts IS NOT NULL
    GROUP BY 1
)
SELECT c.carrier_id,
       c.carrier_name,
       c.service_level,
       c.destination_state,
       c.promised_days_min,
       c.promised_days_max,
       c.cost_per_kg_brl,
       c.on_time_target_pct,
       a.delivered_orders,
       a.avg_delivery_days,
       a.on_time_pct,
       a.avg_days_vs_estimate,
       round(a.on_time_pct - c.on_time_target_pct, 2)            AS on_time_gap_vs_target_pp,
       round(a.avg_delivery_days - c.promised_days_max, 2)       AS avg_days_vs_promised_max,
       CASE WHEN a.on_time_pct IS NULL THEN 'no orders'
            WHEN a.on_time_pct >= c.on_time_target_pct THEN 'meets target'
            ELSE 'below target' END                              AS status,
       true AS includes_synthetic_figures
FROM warehouse.dim_carrier_sla c
LEFT JOIN actual a ON a.destination_state = c.destination_state
ORDER BY c.carrier_id, c.destination_state;

-- ---------------------------------------------------------------------------
-- 4. Data quality scorecard
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS marts.mart_data_quality CASCADE;
CREATE TABLE marts.mart_data_quality AS
WITH checks AS (
    SELECT 'orders' AS area, 'Orders in the warehouse equal staging' AS check_name,
           (SELECT count(*) FROM warehouse.fact_orders)::numeric AS metric_value,
           (SELECT count(*) FROM staging.stg_orders)::numeric    AS expected_value,
           'count' AS unit
    UNION ALL
    SELECT 'orders', 'Distinct order ids in the fact table',
           (SELECT count(DISTINCT order_id) FROM warehouse.fact_orders)::numeric,
           (SELECT count(*) FROM warehouse.fact_orders)::numeric, 'count'
    UNION ALL
    SELECT 'revenue', 'Product revenue (R$)',
           (SELECT round(sum(price), 2) FROM warehouse.fact_order_items)::numeric,
           (SELECT round(sum(product_revenue), 2) FROM warehouse.fact_orders)::numeric, 'BRL'
    UNION ALL
    SELECT 'revenue', 'GMV including freight (R$)',
           (SELECT round(sum(line_total), 2) FROM warehouse.fact_order_items)::numeric,
           (SELECT round(sum(gmv), 2) FROM warehouse.fact_orders)::numeric, 'BRL'
    UNION ALL
    SELECT 'items', 'Order items in the fact table',
           (SELECT count(*) FROM warehouse.fact_order_items)::numeric,
           (SELECT count(*) FROM staging.stg_order_items)::numeric, 'count'
    UNION ALL
    SELECT 'customers', 'Customers with at least one order',
           (SELECT count(DISTINCT customer_key) FROM warehouse.fact_orders)::numeric,
           (SELECT count(*) FROM warehouse.dim_customer)::numeric, 'count'
    UNION ALL
    SELECT 'payments', 'Orders where items and payments differ by more than R$0.01',
           (SELECT count(*) FROM (
                SELECT o.order_id
                FROM warehouse.fact_orders o
                JOIN warehouse.fact_order_items i ON i.order_id = o.order_id
                GROUP BY o.order_id, o.payment_total
                HAVING abs(sum(i.line_total) - o.payment_total) > 0.01) x)::numeric,
           0::numeric, 'orders'
    UNION ALL
    SELECT 'delivery', 'Delivered orders with a delivery timestamp',
           (SELECT count(*) FROM warehouse.fact_orders WHERE delivered_ts IS NOT NULL)::numeric,
           (SELECT count(*) FROM warehouse.fact_orders WHERE order_status = 'delivered')::numeric, 'count'
    UNION ALL
    SELECT 'delivery', 'Delivered orders with negative delivery days',
           (SELECT count(*) FROM warehouse.fact_orders WHERE delivery_days < 0)::numeric,
           0::numeric, 'count'
    UNION ALL
    SELECT 'ledger', 'Ledger revenue equals delivered product revenue (R$)',
           (SELECT round(sum(amount_brl), 2) FROM warehouse.fact_finance_ledger WHERE entry_type = 'revenue')::numeric,
           (SELECT round(sum(product_revenue), 2) FROM warehouse.fact_orders WHERE delivered_ts IS NOT NULL)::numeric, 'BRL'
    UNION ALL
    SELECT 'ledger', 'Refund entries without an amount',
           (SELECT count(*) FROM warehouse.fact_finance_ledger WHERE entry_type = 'refund' AND amount_brl IS NULL)::numeric,
           0::numeric, 'rows'
    UNION ALL
    SELECT 'inventory', 'Inventory rows that join to a product',
           (SELECT count(*) FROM warehouse.fact_inventory_monthly inv
              JOIN warehouse.dim_product p ON p.product_key = inv.product_key)::numeric,
           (SELECT count(*) FROM warehouse.fact_inventory_monthly)::numeric, 'rows'
    UNION ALL
    SELECT 'inventory', 'Inventory rows with negative stock on hand',
           (SELECT count(*) FROM warehouse.fact_inventory_monthly WHERE stock_on_hand_qty < 0)::numeric,
           0::numeric, 'rows'
    UNION ALL
    SELECT 'finance', 'Months where synthetic hub opex exceeds gross profit',
           (SELECT count(*) FROM (
                SELECT p.month FROM marts.mart_financial_pnl p
                WHERE p.warehouse_opex_monthly_synthetic > p.gross_profit) x)::numeric,
           0::numeric, 'months'
    UNION ALL
    SELECT 'synthetic', 'Synthetic tables registered',
           (SELECT count(*) FROM warehouse.synthetic_data_register)::numeric,
           7::numeric, 'tables'
    UNION ALL
    SELECT 'synthetic', 'Synthetic tables with zero rows',
           (SELECT count(*) FROM warehouse.synthetic_data_register WHERE row_count = 0)::numeric,
           0::numeric, 'tables'
)
SELECT area,
       check_name,
       metric_value,
       expected_value,
       unit,
       round(metric_value - expected_value, 2)                       AS difference,
       CASE WHEN abs(metric_value - expected_value) <= 0.01 THEN 'pass' ELSE 'review' END AS status,
       CASE WHEN abs(metric_value - expected_value) <= 0.01 THEN 'low' ELSE 'medium' END  AS severity
FROM checks
ORDER BY area, check_name;

-- ---------------------------------------------------------------------------
-- 5. Metric bridge: why Project A and Project B report different headline
--    numbers. Same source data, different definitions and windows.
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS marts.mart_metric_bridge CASCADE;
CREATE TABLE marts.mart_metric_bridge AS
WITH v2_window AS (SELECT DATE '2017-01-01' AS d0, DATE '2018-09-01' AS d1)
SELECT 'product revenue, V2 analysis window' AS metric,
       'SUM(order item price) for orders placed 2017-01-01 to 2018-08-31' AS definition,
       '2017-01-01 to 2018-08-31' AS window,
       (SELECT round(sum(i.price), 2) FROM warehouse.fact_order_items i, v2_window w
         WHERE i.date_key >= w.d0 AND i.date_key < w.d1) AS value
UNION ALL
SELECT 'GMV incl freight, V2 analysis window',
       'SUM(order item price + freight) for orders placed 2017-01-01 to 2018-08-31',
       '2017-01-01 to 2018-08-31',
       (SELECT round(sum(i.line_total), 2) FROM warehouse.fact_order_items i, v2_window w
         WHERE i.date_key >= w.d0 AND i.date_key < w.d1)
UNION ALL
SELECT 'product revenue, full data',
       'SUM(order item price) for every order in the dataset',
       '2016-09-04 to 2018-10-17',
       (SELECT round(sum(i.price), 2) FROM warehouse.fact_order_items i)
UNION ALL
SELECT 'GMV incl freight, full data',
       'SUM(order item price + freight) for every order in the dataset',
       '2016-09-04 to 2018-10-17',
       (SELECT round(sum(i.line_total), 2) FROM warehouse.fact_order_items i)
UNION ALL
SELECT 'Project A GMV (delivered + shipped, price only)',
       'SUM(price) where the order was delivered or shipped, full data',
       '2016-09-04 to 2018-10-17',
       (SELECT round(sum(i.price), 2) FROM warehouse.fact_order_items i
         WHERE i.order_status IN ('delivered', 'shipped'))
UNION ALL
SELECT 'Project A product revenue (delivered only, ledger)',
       'SUM(price) of delivered orders, as recorded in the imported ledger revenue entries',
       '2016-09-04 to 2018-10-17',
       (SELECT round(sum(amount_brl), 2) FROM warehouse.fact_finance_ledger WHERE entry_type = 'revenue');
