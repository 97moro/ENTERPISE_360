-- ENTERPRISE 360 - feature marts consumed by the machine-learning layer.
-- Features live in SQL so the notebook, the training script and the app all see
-- exactly the same numbers.

DROP TABLE IF EXISTS marts.mart_customer_features CASCADE;
CREATE TABLE marts.mart_customer_features AS
WITH base AS (
    SELECT customer_key,
           min(purchase_ts) AS first_order_ts,
           max(purchase_ts) AS last_order_ts,
           count(*) AS frequency,
           sum(product_revenue) AS monetary,
           sum(item_lines) AS items,
           avg(review_score) AS avg_review,
           count(*) FILTER (WHERE is_late) AS late_orders,
           max(customer_state) AS state,
           count(DISTINCT date_trunc('month', purchase_ts)) AS active_months
    FROM warehouse.fact_orders
    WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
    GROUP BY 1
),
cats AS (
    SELECT customer_key, count(DISTINCT category_en) AS categories
    FROM warehouse.fact_order_items
    WHERE date_key >= DATE '2017-01-01' AND date_key < DATE '2018-09-01'
    GROUP BY 1
),
second_buy AS (
    SELECT f.customer_key,
           min(o.purchase_ts) AS second_order_ts
    FROM warehouse.fact_orders f
    JOIN warehouse.fact_orders o
      ON o.customer_key = f.customer_key AND o.purchase_ts > f.purchase_ts
    WHERE f.purchase_ts >= TIMESTAMP '2017-01-01' AND f.purchase_ts < TIMESTAMP '2018-09-01'
    GROUP BY 1
)
SELECT b.customer_key,
       b.first_order_ts::date AS first_order_date,
       b.last_order_ts::date  AS last_order_date,
       (DATE '2018-09-01' - b.last_order_ts::date) AS recency_days,
       b.frequency,
       round(b.monetary, 2) AS monetary,
       round(b.monetary / b.frequency, 2) AS avg_order_value,
       b.items,
       round(b.avg_review, 2) AS avg_review,
       b.late_orders,
       b.state,
       b.active_months,
       coalesce(c.categories, 1) AS categories,
       (b.first_order_ts::date - DATE '2017-01-01') AS cohort_age_days,
       (s.second_order_ts IS NOT NULL) AS repeated,
       CASE WHEN s.second_order_ts IS NOT NULL
            THEN (s.second_order_ts::date - b.first_order_ts::date) END AS days_to_second_order,
       CASE WHEN (DATE '2018-09-01' - b.first_order_ts::date) >= 180
            THEN (s.second_order_ts IS NOT NULL
                  AND s.second_order_ts <= b.first_order_ts + INTERVAL '180 days')
       END AS repeat_within_180d
FROM base b
LEFT JOIN cats c ON c.customer_key = b.customer_key
LEFT JOIN second_buy s ON s.customer_key = b.customer_key;

DROP TABLE IF EXISTS marts.mart_delivery_features CASCADE;
CREATE TABLE marts.mart_delivery_features AS
SELECT o.order_id,
       o.purchase_ts,
       o.date_key,
       o.customer_state,
       o.seller_state_main,
       (o.customer_state = o.seller_state_main) AS same_state,
       o.item_lines,
       o.distinct_sellers,
       o.distinct_products,
       o.product_revenue,
       o.freight_revenue,
       round(o.freight_revenue / nullif(o.product_revenue, 0), 4) AS freight_ratio,
       o.max_installments,
       o.primary_payment_type,
       extract(month FROM o.purchase_ts)::int AS purchase_month,
       extract(isodow FROM o.purchase_ts)::int AS purchase_dow,
       extract(hour FROM o.purchase_ts)::int AS purchase_hour,
       (o.estimated_ts::date - o.purchase_ts::date) AS promised_days,
       o.delivery_days,
       o.days_vs_estimate,
       o.is_late,
       o.review_score,
       i.category_en
FROM warehouse.fact_orders o
LEFT JOIN LATERAL (
    SELECT category_en FROM warehouse.fact_order_items
    WHERE order_id = o.order_id ORDER BY price DESC LIMIT 1
) i ON true
WHERE o.purchase_ts >= TIMESTAMP '2017-01-01' AND o.purchase_ts < TIMESTAMP '2018-09-01'
  AND o.delivered_ts IS NOT NULL AND o.estimated_ts IS NOT NULL AND o.is_late IS NOT NULL;

DROP TABLE IF EXISTS marts.mart_demand_series CASCADE;
CREATE TABLE marts.mart_demand_series AS
SELECT date_trunc('week', i.date_key)::date AS week_start,
       i.category_en,
       count(*) AS units,
       count(DISTINCT i.order_id) AS orders,
       round(sum(i.price), 2) AS revenue,
       round(avg(i.price), 2) AS avg_price
FROM warehouse.fact_order_items i
WHERE i.date_key >= DATE '2017-01-01' AND i.date_key < DATE '2018-09-01'
  AND i.category_en IN (
      SELECT category_en FROM marts.mart_category_performance ORDER BY revenue DESC LIMIT 10
  )
GROUP BY 1, 2
ORDER BY 1, 2;

DROP TABLE IF EXISTS marts.mart_sales_series CASCADE;
CREATE TABLE marts.mart_sales_series AS
SELECT date_trunc('week', purchase_ts)::date AS week_start,
       count(*) AS orders,
       round(sum(product_revenue), 2) AS revenue,
       round(avg(product_revenue), 2) AS avg_order_value,
       round(100.0 * count(*) FILTER (WHERE is_late)
             / nullif(count(*) FILTER (WHERE is_late IS NOT NULL), 0), 2) AS late_rate_pct
FROM warehouse.fact_orders
WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
GROUP BY 1 ORDER BY 1;

-- Churn / repeat-purchase features. Everything here is known at (or within
-- days of) the FIRST order, so the model cannot peek at later behaviour.
DROP TABLE IF EXISTS marts.mart_churn_features CASCADE;
CREATE TABLE marts.mart_churn_features AS
WITH first_order AS (
    SELECT DISTINCT ON (customer_key)
           customer_key, order_id, purchase_ts, date_key, customer_state,
           product_revenue, freight_revenue, item_lines, max_installments,
           primary_payment_type, estimated_ts, review_score
    FROM warehouse.fact_orders
    WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
    ORDER BY customer_key, purchase_ts
),
first_item AS (
    SELECT DISTINCT ON (i.order_id) i.order_id, i.category_en, i.price
    FROM warehouse.fact_order_items i
    ORDER BY i.order_id, i.price DESC
),
label AS (
    SELECT f.customer_key,
           EXISTS (
               SELECT 1 FROM warehouse.fact_orders o
               WHERE o.customer_key = f.customer_key
                 AND o.purchase_ts > f.purchase_ts
                 AND o.purchase_ts <= f.purchase_ts + INTERVAL '180 days'
           ) AS repeated_180d,
           coalesce((
               SELECT sum(o.product_revenue) FROM warehouse.fact_orders o
               WHERE o.customer_key = f.customer_key
                 AND o.purchase_ts > f.purchase_ts
                 AND o.purchase_ts <= f.purchase_ts + INTERVAL '180 days'
           ), 0) AS future_180d_revenue
    FROM first_order f
    WHERE f.purchase_ts <= TIMESTAMP '2018-09-01' - INTERVAL '180 days'
)
SELECT f.customer_key,
       f.order_id AS first_order_id,
       f.purchase_ts AS first_order_ts,
       f.date_key AS first_order_date,
       f.customer_state,
       f.product_revenue AS first_order_value,
       f.freight_revenue AS first_order_freight,
       f.item_lines,
       f.max_installments,
       f.primary_payment_type,
       extract(month FROM f.purchase_ts)::int AS purchase_month,
       extract(isodow FROM f.purchase_ts)::int AS purchase_dow,
       extract(hour FROM f.purchase_ts)::int AS purchase_hour,
       (f.estimated_ts::date - f.purchase_ts::date) AS promised_days,
       i.category_en AS first_category,
       l.repeated_180d,
       l.future_180d_revenue
FROM first_order f
LEFT JOIN first_item i ON i.order_id = f.order_id
JOIN label l ON l.customer_key = f.customer_key;
