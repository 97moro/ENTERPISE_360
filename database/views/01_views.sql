-- ENTERPRISE 360 - reusable views for the application layer
CREATE OR REPLACE VIEW warehouse.vw_order_360 AS
SELECT o.order_id, o.purchase_ts, o.date_key, o.order_status,
       o.customer_key, o.customer_state, o.seller_state_main,
       o.item_lines, o.product_revenue, o.freight_revenue, o.gmv,
       o.payment_total, o.primary_payment_type, o.max_installments,
       o.delivery_days, o.days_vs_estimate, o.is_late, o.review_score,
       CASE WHEN o.is_late THEN 'late' WHEN o.delivered_ts IS NOT NULL THEN 'on time' END AS delivery_outcome
FROM warehouse.fact_orders o;

CREATE OR REPLACE VIEW warehouse.vw_customer_360 AS
SELECT f.customer_key, c.state, c.city,
       f.frequency, f.monetary, f.avg_order_value, f.recency_days,
       f.first_order_date, f.last_order_date, f.avg_review, f.late_orders, f.categories,
       r.segment, r.r_score, r.f_score
FROM marts.mart_customer_features f
LEFT JOIN warehouse.dim_customer c ON c.customer_key = f.customer_key
LEFT JOIN marts.mart_customer_rfm r ON r.customer_key = f.customer_key;

CREATE OR REPLACE VIEW warehouse.vw_product_360 AS
SELECT p.product_key, p.category_en, p.weight_g, p.volume_cm3, p.photos_qty,
       m.revenue, m.units_sold, m.orders, m.avg_price, m.avg_review_score,
       m.late_rate_pct, m.revenue_rank, m.cumulative_revenue_pct,
       f.gross_profit, f.gross_margin_pct, f.returns_count, f.net_profit
FROM warehouse.dim_product p
LEFT JOIN marts.mart_product_performance m ON m.product_key = p.product_key
LEFT JOIN marts.mart_product_profitability f ON f.product_key = p.product_key;

CREATE OR REPLACE VIEW warehouse.vw_delivery_sla AS
SELECT date_key,
       count(*) AS orders,
       count(*) FILTER (WHERE is_late) AS late_orders,
       round(100.0 * count(*) FILTER (WHERE is_late)
             / nullif(count(*) FILTER (WHERE is_late IS NOT NULL), 0), 2) AS late_rate_pct,
       round(avg(delivery_days) FILTER (WHERE delivery_days IS NOT NULL), 2) AS avg_delivery_days,
       round(avg(days_vs_estimate) FILTER (WHERE days_vs_estimate IS NOT NULL), 2) AS avg_days_vs_estimate
FROM warehouse.fact_orders
WHERE delivered_ts IS NOT NULL AND estimated_ts IS NOT NULL
GROUP BY 1;

CREATE OR REPLACE VIEW warehouse.vw_finance_monthly AS
SELECT year_month, month, orders, revenue, freight_revenue,
       cogs_synthetic, gross_profit, gross_margin_pct,
       marketing_spend_synthetic, refunds_synthetic, returns_count,
       contribution_margin, contribution_margin_pct, includes_synthetic_figures
FROM marts.mart_financial_monthly;
