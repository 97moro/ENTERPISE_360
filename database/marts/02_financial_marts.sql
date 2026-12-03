-- ENTERPRISE 360 - financial marts
-- IMPORTANT: cost, marketing and returns figures come from the SYNTHETIC
-- extension tables (see data/data_dictionary/synthetic_extensions.md).
-- Revenue, freight and payment figures are real.

DROP TABLE IF EXISTS marts.mart_financial_monthly CASCADE;
CREATE TABLE marts.mart_financial_monthly AS
WITH rev AS (
    SELECT date_trunc('month', o.purchase_ts)::date AS month,
           round(sum(o.product_revenue), 2) AS revenue,
           round(sum(o.freight_revenue), 2) AS freight_revenue,
           count(*) AS orders
    FROM warehouse.fact_orders o
    WHERE o.purchase_ts >= TIMESTAMP '2017-01-01' AND o.purchase_ts < TIMESTAMP '2018-09-01'
    GROUP BY 1
),
cogs AS (
    SELECT date_trunc('month', i.date_key)::date AS month,
           round(sum(c.unit_cost), 2) AS cogs
    FROM warehouse.fact_order_items i
    JOIN warehouse.dim_product_cost c ON c.product_key = i.product_key
    WHERE i.date_key >= DATE '2017-01-01' AND i.date_key < DATE '2018-09-01'
    GROUP BY 1
),
mkt AS (
    SELECT month, round(sum(spend), 2) AS marketing_spend
    FROM warehouse.fact_marketing_spend GROUP BY 1
),
ret AS (
    SELECT date_trunc('month', r.return_date)::date AS month,
           round(sum(r.refund_amount), 2) AS refunds,
           count(*) AS returns
    FROM warehouse.fact_returns r GROUP BY 1
)
SELECT to_char(rev.month, 'YYYY-MM') AS year_month,
       rev.month,
       rev.orders,
       rev.revenue,
       rev.freight_revenue,
       coalesce(cogs.cogs, 0)                       AS cogs_synthetic,
       round(rev.revenue - coalesce(cogs.cogs, 0), 2) AS gross_profit,
       round(100.0 * (rev.revenue - coalesce(cogs.cogs, 0)) / nullif(rev.revenue, 0), 2) AS gross_margin_pct,
       coalesce(mkt.marketing_spend, 0)             AS marketing_spend_synthetic,
       coalesce(ret.refunds, 0)                     AS refunds_synthetic,
       coalesce(ret.returns, 0)                     AS returns_count,
       round(rev.revenue - coalesce(cogs.cogs, 0) - coalesce(mkt.marketing_spend, 0)
             - coalesce(ret.refunds, 0), 2)         AS contribution_margin,
       round(100.0 * (rev.revenue - coalesce(cogs.cogs, 0) - coalesce(mkt.marketing_spend, 0)
             - coalesce(ret.refunds, 0)) / nullif(rev.revenue, 0), 2) AS contribution_margin_pct,
       true AS includes_synthetic_figures
FROM rev
LEFT JOIN cogs ON cogs.month = rev.month
LEFT JOIN mkt  ON mkt.month  = rev.month
LEFT JOIN ret  ON ret.month  = rev.month
ORDER BY rev.month;

DROP TABLE IF EXISTS marts.mart_product_profitability CASCADE;
CREATE TABLE marts.mart_product_profitability AS
WITH sales AS (
    SELECT i.product_key,
           max(i.category_en) AS category_en,
           sum(i.price) AS revenue,
           count(*) AS units
    FROM warehouse.fact_order_items i
    WHERE i.date_key >= DATE '2017-01-01' AND i.date_key < DATE '2018-09-01'
    GROUP BY 1
),
returns AS (
    SELECT product_key, count(*) AS returns, sum(refund_amount) AS refunds
    FROM warehouse.fact_returns GROUP BY 1
)
SELECT s.product_key,
       s.category_en,
       round(s.revenue, 2) AS revenue,
       s.units,
       round(c.unit_cost * s.units, 2) AS cogs_synthetic,
       round(s.revenue - c.unit_cost * s.units, 2) AS gross_profit,
       round(100.0 * (s.revenue - c.unit_cost * s.units) / nullif(s.revenue, 0), 2) AS gross_margin_pct,
       coalesce(r.returns, 0) AS returns_count,
       coalesce(r.refunds, 0) AS refunds_synthetic,
       round(s.revenue - c.unit_cost * s.units - coalesce(r.refunds, 0), 2) AS net_profit,
       true AS includes_synthetic_figures
FROM sales s
JOIN warehouse.dim_product_cost c ON c.product_key = s.product_key
LEFT JOIN returns r ON r.product_key = s.product_key
ORDER BY gross_profit DESC;

DROP TABLE IF EXISTS marts.mart_channel_performance CASCADE;
CREATE TABLE marts.mart_channel_performance AS
WITH m AS (
    SELECT month, channel, spend, impressions, clicks, avg_cpc
    FROM warehouse.fact_marketing_spend
),
monthly_revenue AS (
    SELECT date_trunc('month', purchase_ts)::date AS month,
           sum(product_revenue) AS revenue
    FROM warehouse.fact_orders
    WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
    GROUP BY 1
),
share AS (
    SELECT month, channel,
           spend / sum(spend) OVER (PARTITION BY month) AS channel_share
    FROM m
)
SELECT s.channel,
       round(sum(m.spend), 2) AS spend_synthetic,
       sum(m.impressions) AS impressions,
       sum(m.clicks) AS clicks,
       round(100.0 * sum(m.clicks) / nullif(sum(m.impressions), 0), 2) AS ctr_pct,
       round(sum(m.spend) / nullif(sum(m.clicks), 0), 2) AS cpc,
       round(sum(s.channel_share * r.revenue), 2) AS attributed_revenue,
       round(sum(s.channel_share * r.revenue) / nullif(sum(m.spend), 0), 2) AS roas,
       true AS includes_synthetic_figures
FROM m
JOIN share s ON s.month = m.month AND s.channel = m.channel
JOIN monthly_revenue r ON r.month = m.month
GROUP BY 1 ORDER BY spend_synthetic DESC;

DROP TABLE IF EXISTS marts.mart_returns_summary CASCADE;
CREATE TABLE marts.mart_returns_summary AS
SELECT to_char(r.return_date, 'YYYY-MM') AS year_month,
       coalesce(i.category_en, 'unknown') AS category_en,
       count(*) AS returns,
       round(sum(r.refund_amount), 2) AS refunds,
       count(*) FILTER (WHERE r.reason = 'late_delivery') AS late_related,
       true AS includes_synthetic_figures
FROM warehouse.fact_returns r
LEFT JOIN warehouse.fact_order_items i
       ON i.order_id = r.order_id AND i.order_item_id = r.order_item_id
GROUP BY 1, 2
ORDER BY 1, 3 DESC;

DROP TABLE IF EXISTS marts.mart_returns_by_reason CASCADE;
CREATE TABLE marts.mart_returns_by_reason AS
SELECT reason,
       count(*) AS returns,
       round(sum(refund_amount), 2) AS refunds,
       round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS share_pct,
       true AS includes_synthetic_figures
FROM warehouse.fact_returns
GROUP BY 1 ORDER BY returns DESC;
