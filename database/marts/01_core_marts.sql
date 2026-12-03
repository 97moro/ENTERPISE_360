-- ENTERPRISE 360 - core marts (real Olist data only)
-- Analysis window: 2017-01-01 .. 2018-08-31, the period where the dataset is complete.

DROP TABLE IF EXISTS marts.mart_executive_kpis CASCADE;
CREATE TABLE marts.mart_executive_kpis AS
WITH b AS (
    SELECT * FROM warehouse.fact_orders
    WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
),
repeat AS (
    SELECT customer_key, count(*) AS orders FROM b GROUP BY 1
)
SELECT
    round(sum(b.product_revenue), 2)                          AS product_revenue,
    round(sum(b.gmv), 2)                                      AS gmv,
    count(*)                                                  AS orders,
    count(DISTINCT b.customer_key)                            AS customers,
    round(sum(b.product_revenue) / count(*), 2)               AS avg_order_value,
    sum(b.item_lines)                                         AS items_sold,
    (SELECT count(*) FROM repeat WHERE orders > 1)            AS repeat_customers,
    round(100.0 * (SELECT count(*) FROM repeat WHERE orders > 1)
          / count(DISTINCT b.customer_key), 2)                AS repeat_customer_rate_pct,
    round(100.0 * count(*) FILTER (WHERE b.is_late)
          / nullif(count(*) FILTER (WHERE b.is_late IS NOT NULL), 0), 2) AS late_delivery_rate_pct,
    round(avg(b.delivery_days) FILTER (WHERE b.delivery_days IS NOT NULL), 2) AS avg_delivery_days,
    round(avg(b.review_score) FILTER (WHERE b.review_score IS NOT NULL), 2)   AS avg_review_score,
    count(*) FILTER (WHERE b.review_score IS NOT NULL)        AS reviewed_orders,
    round(100.0 * sum(b.freight_revenue) / sum(b.gmv), 2)     AS freight_share_pct
FROM b;

DROP TABLE IF EXISTS marts.mart_monthly_revenue CASCADE;
CREATE TABLE marts.mart_monthly_revenue AS
WITH m AS (
    SELECT to_char(purchase_ts, 'YYYY-MM') AS year_month,
           date_trunc('month', purchase_ts)::date AS month_start,
           round(sum(product_revenue), 2) AS revenue,
           round(sum(gmv), 2) AS gmv,
           count(*) AS orders,
           count(DISTINCT customer_key) AS customers,
           round(sum(product_revenue) / count(*), 2) AS avg_order_value
    FROM warehouse.fact_orders
    WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
    GROUP BY 1, 2
)
SELECT year_month, month_start, revenue, gmv, orders, customers, avg_order_value,
       round(100.0 * (revenue - lag(revenue) OVER (ORDER BY month_start))
             / nullif(lag(revenue) OVER (ORDER BY month_start), 0), 1) AS mom_growth_pct,
       round(100.0 * (revenue - lag(revenue, 12) OVER (ORDER BY month_start))
             / nullif(lag(revenue, 12) OVER (ORDER BY month_start), 0), 1) AS yoy_growth_pct
FROM m
ORDER BY month_start;

DROP TABLE IF EXISTS marts.mart_category_performance CASCADE;
CREATE TABLE marts.mart_category_performance AS
WITH c AS (
    SELECT category_en,
           round(sum(price), 2) AS revenue,
           count(DISTINCT order_id) AS orders,
           count(*) AS items,
           round(avg(price), 2) AS avg_item_price,
           round(100.0 * count(*) FILTER (WHERE is_late)
                 / nullif(count(*) FILTER (WHERE is_late IS NOT NULL), 0), 2) AS late_rate_pct,
           round(avg(delivery_days) FILTER (WHERE delivery_days IS NOT NULL), 1) AS avg_delivery_days,
           round(avg(review_score) FILTER (WHERE review_score IS NOT NULL), 2) AS avg_review_score
    FROM warehouse.fact_order_items
    WHERE date_key >= DATE '2017-01-01' AND date_key < DATE '2018-09-01'
    GROUP BY 1
)
SELECT category_en, revenue, orders, items, avg_item_price,
       round(100.0 * revenue / sum(revenue) OVER (), 2) AS revenue_share_pct,
       round(100.0 * sum(revenue) OVER (ORDER BY revenue DESC ROWS UNBOUNDED PRECEDING)
             / sum(revenue) OVER (), 2) AS cumulative_revenue_pct,
       late_rate_pct, avg_delivery_days, avg_review_score
FROM c
ORDER BY revenue DESC;

DROP TABLE IF EXISTS marts.mart_customer_rfm CASCADE;
CREATE TABLE marts.mart_customer_rfm AS
WITH snapshot AS (SELECT DATE '2018-09-01' AS d),
cust AS (
    SELECT customer_key,
           max(purchase_ts::date) AS last_purchase,
           count(*) AS frequency,
           sum(product_revenue) AS monetary,
           round(avg(product_revenue), 2) AS avg_order_value
    FROM warehouse.fact_orders
    WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
    GROUP BY 1
),
scored AS (
    SELECT c.*,
           (s.d - c.last_purchase) AS recency_days,
           CASE WHEN (s.d - c.last_purchase) <= 60  THEN 5
                WHEN (s.d - c.last_purchase) <= 120 THEN 4
                WHEN (s.d - c.last_purchase) <= 240 THEN 3
                WHEN (s.d - c.last_purchase) <= 365 THEN 2
                ELSE 1 END AS r_score,
           CASE WHEN c.frequency >= 5 THEN 5
                WHEN c.frequency = 4  THEN 4
                WHEN c.frequency = 3  THEN 3
                WHEN c.frequency = 2  THEN 2
                ELSE 1 END AS f_score
    FROM cust c CROSS JOIN snapshot s
),
seg AS (
    SELECT *,
           CASE WHEN r_score >= 4 AND f_score >= 3 THEN 'Champions'
                WHEN r_score >= 3 AND f_score >= 2 THEN 'Loyal'
                WHEN r_score >= 4 AND f_score = 1  THEN 'Recent one-timers'
                WHEN r_score = 3  AND f_score = 1  THEN 'Promising one-timers'
                WHEN r_score <= 2 AND f_score >= 2 THEN 'At risk'
                ELSE 'Hibernating' END AS segment
    FROM scored
)
SELECT customer_key, last_purchase, recency_days, frequency, monetary, avg_order_value,
       r_score, f_score, segment
FROM seg;

DROP TABLE IF EXISTS marts.mart_cohort_retention CASCADE;
CREATE TABLE marts.mart_cohort_retention AS
WITH firsts AS (
    SELECT customer_key, date_trunc('month', min(purchase_ts))::date AS cohort_month
    FROM warehouse.fact_orders
    WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
    GROUP BY 1
),
sizes AS (
    SELECT cohort_month, count(*) AS cohort_size FROM firsts GROUP BY 1
),
activity AS (
    SELECT f.cohort_month,
           (date_trunc('month', o.purchase_ts)::date - f.cohort_month) / 30 AS month_offset,
           count(DISTINCT o.customer_key) AS active_customers
    FROM firsts f
    JOIN warehouse.fact_orders o USING (customer_key)
    WHERE o.purchase_ts >= TIMESTAMP '2017-01-01' AND o.purchase_ts < TIMESTAMP '2018-09-01'
    GROUP BY 1, 2
)
SELECT to_char(a.cohort_month, 'YYYY-MM') AS cohort,
       s.cohort_size,
       a.month_offset,
       a.active_customers,
       round(100.0 * a.active_customers / s.cohort_size, 2) AS retention_pct
FROM activity a JOIN sizes s USING (cohort_month)
WHERE a.month_offset BETWEEN 0 AND 6
ORDER BY 1, 3;

DROP TABLE IF EXISTS marts.mart_delivery_performance CASCADE;
CREATE TABLE marts.mart_delivery_performance AS
SELECT to_char(purchase_ts, 'YYYY-MM') AS year_month,
       count(*) AS delivered_orders,
       round(100.0 * count(*) FILTER (WHERE NOT is_late) / count(*), 2) AS on_time_pct,
       round(100.0 * count(*) FILTER (WHERE is_late) / count(*), 2) AS late_pct,
       round(avg(delivery_days), 2) AS avg_delivery_days,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY delivery_days) AS median_delivery_days,
       round(avg(days_vs_estimate), 2) AS avg_days_vs_estimate,
       round(avg(review_score), 2) AS avg_review_score
FROM warehouse.fact_orders
WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
  AND delivered_ts IS NOT NULL AND estimated_ts IS NOT NULL
GROUP BY 1 ORDER BY 1;

DROP TABLE IF EXISTS marts.mart_delivery_vs_reviews CASCADE;
CREATE TABLE marts.mart_delivery_vs_reviews AS
SELECT CASE WHEN is_late THEN 'late' ELSE 'on time' END AS delivery_outcome,
       count(*) AS orders,
       round(avg(review_score), 2) AS avg_review_score,
       round(100.0 * count(*) FILTER (WHERE review_score <= 2) / count(*), 2) AS low_score_pct,
       round(100.0 * count(*) FILTER (WHERE review_score = 5) / count(*), 2) AS five_star_pct,
       round(avg(delivery_days), 1) AS avg_delivery_days,
       round(avg(days_vs_estimate), 1) AS avg_days_vs_estimate
FROM warehouse.fact_orders
WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
  AND delivered_ts IS NOT NULL AND estimated_ts IS NOT NULL AND review_score IS NOT NULL
GROUP BY 1 ORDER BY 1;

DROP TABLE IF EXISTS marts.mart_state_performance CASCADE;
CREATE TABLE marts.mart_state_performance AS
WITH b AS (
    SELECT * FROM warehouse.fact_orders
    WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
      AND customer_state IS NOT NULL
)
SELECT customer_state AS state,
       round(sum(product_revenue), 2) AS revenue,
       round(100.0 * sum(product_revenue) / sum(sum(product_revenue)) OVER (), 2) AS revenue_share_pct,
       count(*) AS orders,
       count(DISTINCT customer_key) AS customers,
       round(sum(product_revenue) / count(*), 2) AS avg_order_value,
       round(100.0 * count(*) FILTER (WHERE is_late)
             / nullif(count(*) FILTER (WHERE is_late IS NOT NULL), 0), 2) AS late_rate_pct,
       round(avg(delivery_days) FILTER (WHERE delivery_days IS NOT NULL), 1) AS avg_delivery_days,
       round(100.0 * sum(freight_revenue) / nullif(sum(gmv), 0), 2) AS freight_share_pct,
       round(avg(review_score) FILTER (WHERE review_score IS NOT NULL), 2) AS avg_review_score
FROM b
GROUP BY 1
HAVING count(*) >= 100
ORDER BY revenue DESC;

DROP TABLE IF EXISTS marts.mart_seller_performance CASCADE;
CREATE TABLE marts.mart_seller_performance AS
WITH s AS (
    SELECT seller_key,
           round(sum(price), 2) AS revenue,
           count(DISTINCT order_id) AS orders,
           count(*) AS items,
           count(DISTINCT category_en) AS categories,
           round(avg(price), 2) AS avg_item_price,
           round(100.0 * count(*) FILTER (WHERE is_late)
                 / nullif(count(*) FILTER (WHERE is_late IS NOT NULL), 0), 2) AS late_rate_pct,
           round(avg(review_score) FILTER (WHERE review_score IS NOT NULL), 2) AS avg_review_score
    FROM warehouse.fact_order_items
    WHERE date_key >= DATE '2017-01-01' AND date_key < DATE '2018-09-01'
    GROUP BY 1
), r AS (
    SELECT s.*,
           row_number() OVER (ORDER BY revenue DESC) AS revenue_rank,
           count(*) OVER () AS seller_count,
           round(100.0 * sum(revenue) OVER (ORDER BY revenue DESC ROWS UNBOUNDED PRECEDING)
                 / sum(revenue) OVER (), 2) AS cumulative_revenue_pct
    FROM s
)
SELECT seller_key, revenue, orders, items, categories, avg_item_price,
       late_rate_pct, avg_review_score, revenue_rank, seller_count,
       round(100.0 * revenue_rank / seller_count, 2) AS seller_rank_pct,
       cumulative_revenue_pct
FROM r
ORDER BY revenue_rank;

DROP TABLE IF EXISTS marts.mart_product_performance CASCADE;
CREATE TABLE marts.mart_product_performance AS
WITH p AS (
    SELECT product_key,
           max(category_en) AS category_en,
           round(sum(price), 2) AS revenue,
           count(*) AS units_sold,
           count(DISTINCT order_id) AS orders,
           round(avg(price), 2) AS avg_price,
           round(avg(freight_value), 2) AS avg_freight,
           round(avg(review_score) FILTER (WHERE review_score IS NOT NULL), 2) AS avg_review_score,
           round(100.0 * count(*) FILTER (WHERE is_late)
                 / nullif(count(*) FILTER (WHERE is_late IS NOT NULL), 0), 2) AS late_rate_pct
    FROM warehouse.fact_order_items
    WHERE date_key >= DATE '2017-01-01' AND date_key < DATE '2018-09-01'
    GROUP BY 1
), ranked AS (
    SELECT p.*,
           row_number() OVER (ORDER BY revenue DESC) AS revenue_rank,
           round(100.0 * sum(revenue) OVER (ORDER BY revenue DESC ROWS UNBOUNDED PRECEDING)
                 / sum(revenue) OVER (), 2) AS cumulative_revenue_pct
    FROM p
)
SELECT * FROM ranked ORDER BY revenue_rank;

DROP TABLE IF EXISTS marts.mart_payment_mix CASCADE;
CREATE TABLE marts.mart_payment_mix AS
SELECT coalesce(primary_payment_type, 'not recorded') AS payment_type,
       count(*) AS orders,
       round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS order_share_pct,
       round(sum(payment_total), 2) AS payment_value,
       round(avg(payment_total), 2) AS avg_order_value,
       round(avg(max_installments), 2) AS avg_installments,
       round(100.0 * count(*) FILTER (WHERE max_installments > 1) / count(*), 2) AS installment_share_pct
FROM warehouse.fact_orders
WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
GROUP BY 1 ORDER BY orders DESC;

DROP TABLE IF EXISTS marts.mart_order_status CASCADE;
CREATE TABLE marts.mart_order_status AS
SELECT order_status,
       count(*) AS orders,
       round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS order_share_pct,
       round(sum(product_revenue), 2) AS product_revenue,
       round(100.0 * sum(product_revenue) / sum(sum(product_revenue)) OVER (), 2) AS revenue_share_pct
FROM warehouse.fact_orders
WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
GROUP BY 1 ORDER BY orders DESC;
