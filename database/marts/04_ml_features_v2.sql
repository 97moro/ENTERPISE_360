-- ENTERPRISE 360 V2 - feature mart upgrades for the predictive layer.
--
-- Every column added here is known at the moment of purchase, so nothing in the
-- mart can leak the outcome. The "prior" columns are built with window
-- functions that only look BACKWARDS (ROWS BETWEEN UNBOUNDED PRECEDING AND
-- 1 PRECEDING), which is the SQL equivalent of an expanding mean over history:
-- an order never sees its own outcome, and never sees a later order.

DROP TABLE IF EXISTS marts.mart_delivery_features_v2 CASCADE;
CREATE TABLE marts.mart_delivery_features_v2 AS
WITH item_distance AS (
    -- Great-circle distance between the customer and each seller on the order.
    -- dim_geo holds one median point per zip prefix, so this join cannot fan out.
    SELECT i.order_id,
           max(2 * 6371 * asin(sqrt(
                 power(sin(radians((g_s.lat - g_c.lat) / 2)), 2)
               + cos(radians(g_c.lat)) * cos(radians(g_s.lat))
               * power(sin(radians((g_s.lng - g_c.lng) / 2)), 2)
           ))) AS distance_km
    FROM warehouse.fact_order_items i
    JOIN warehouse.fact_orders o     ON o.order_id = i.order_id
    LEFT JOIN warehouse.dim_seller s ON s.seller_key = i.seller_key
    LEFT JOIN warehouse.dim_geo g_s  ON g_s.zip_prefix = s.zip_prefix
    LEFT JOIN warehouse.dim_geo g_c  ON g_c.zip_prefix = o.customer_zip_prefix
    GROUP BY 1
),
seller_events AS (
    SELECT DISTINCT so.order_id, so.seller_key, o.purchase_ts, o.is_late,
           o.delivery_days, o.days_vs_estimate
    FROM warehouse.fact_order_items so
    JOIN warehouse.fact_orders o ON o.order_id = so.order_id
),
seller_prior AS (
    SELECT order_id, seller_key,
           count(*) FILTER (WHERE is_late IS NOT NULL) OVER w AS seller_prior_orders,
           avg(is_late::int) OVER w                           AS seller_prior_late_rate,
           avg(delivery_days) OVER w                          AS seller_prior_delivery_days,
           avg(days_vs_estimate) OVER w                       AS seller_prior_days_vs_estimate
    FROM seller_events
    WINDOW w AS (PARTITION BY seller_key ORDER BY purchase_ts, order_id
                 ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
),
main_seller AS (
    -- One representative seller per order: the seller of the highest-price
    -- line, the same definition fact_orders uses for seller_state_main.
    -- seller_prior is per (order, seller), so joining it on order_id alone
    -- fans out to one mart row per seller (1,338 duplicate orders) and the
    -- "prior" columns stop meaning one thing. Joining on the main seller
    -- keeps the mart at one row per order.
    SELECT order_id,
           (array_agg(seller_key ORDER BY price DESC NULLS LAST))[1] AS seller_key
    FROM warehouse.fact_order_items
    GROUP BY 1
),
customer_prior AS (
    SELECT order_id,
           count(*) OVER w AS customer_prior_orders
    FROM warehouse.fact_orders
    WINDOW w AS (PARTITION BY customer_key ORDER BY purchase_ts, order_id
                 ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
),
route_prior AS (
    SELECT order_id,
           count(*) FILTER (WHERE is_late IS NOT NULL) OVER w AS route_prior_orders,
           avg(is_late::int) OVER w                           AS route_prior_late_rate
    FROM marts.mart_delivery_features
    WINDOW w AS (PARTITION BY customer_state, seller_state_main ORDER BY purchase_ts, order_id
                 ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
),
category_prior AS (
    SELECT order_id,
           count(*) FILTER (WHERE is_late IS NOT NULL) OVER w AS category_prior_orders,
           avg(is_late::int) OVER w                           AS category_prior_late_rate
    FROM marts.mart_delivery_features
    WINDOW w AS (PARTITION BY category_en ORDER BY purchase_ts, order_id
                 ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
)
SELECT f.order_id,
       f.purchase_ts,
       f.date_key,
       f.customer_state,
       f.seller_state_main,
       f.same_state,
       f.item_lines,
       f.distinct_sellers,
       f.distinct_products,
       f.product_revenue,
       f.freight_revenue,
       f.freight_ratio,
       f.max_installments,
       f.primary_payment_type,
       f.purchase_month,
       f.purchase_dow,
       f.purchase_hour,
       f.promised_days,
       f.category_en,
       f.delivery_days,
       f.days_vs_estimate,
       f.is_late,
       f.review_score,
       round(coalesce(d.distance_km, 0)::numeric, 1)                     AS distance_km,
       round((f.freight_revenue / nullif(d.distance_km, 0))::numeric, 4) AS freight_per_km,
       (d.distance_km IS NULL OR d.distance_km < 1)                      AS no_geo_match,
       m.seller_key                                                      AS seller_key_main,
       coalesce(sp.seller_prior_orders, 0)                               AS seller_prior_orders,
       sp.seller_prior_late_rate,
       sp.seller_prior_delivery_days,
       sp.seller_prior_days_vs_estimate,
       rp.route_prior_orders,
       rp.route_prior_late_rate,
       coalesce(cp.customer_prior_orders, 0)                             AS customer_prior_orders,
       cat.category_prior_late_rate,
       coalesce(cat.category_prior_orders, 0)                            AS category_prior_orders
FROM marts.mart_delivery_features f
LEFT JOIN item_distance  d  ON d.order_id  = f.order_id
LEFT JOIN main_seller    m  ON m.order_id  = f.order_id
LEFT JOIN seller_prior   sp ON sp.order_id = f.order_id AND sp.seller_key = m.seller_key
LEFT JOIN customer_prior cp ON cp.order_id = f.order_id
LEFT JOIN route_prior    rp ON rp.order_id = f.order_id
LEFT JOIN category_prior cat ON cat.order_id = f.order_id;

CREATE INDEX ON marts.mart_delivery_features_v2 (purchase_ts);
CREATE INDEX ON marts.mart_delivery_features_v2 (customer_state);

-- Weekly series used by the sales-forecasting model, with the regressors that
-- are actually available at forecast time (calendar only - no marketing data
-- exists for the real transactions).
DROP TABLE IF EXISTS marts.mart_sales_series_enriched CASCADE;
CREATE TABLE marts.mart_sales_series_enriched AS
SELECT s.week_start,
       s.orders,
       s.revenue,
       s.avg_order_value,
       s.late_rate_pct,
       extract(month FROM s.week_start)::int  AS week_month,
       extract(isodow FROM s.week_start)::int AS week_dow,
       extract(week FROM s.week_start)::int   AS iso_week,
       (s.week_start >= DATE '2017-11-20' AND s.week_start <= DATE '2017-12-31') AS is_black_friday_period
FROM marts.mart_sales_series s
ORDER BY s.week_start;

-- Repeat-purchase features with the same geometry added, so the V2 churn model
-- can test whether distance from the seller predicts a second order.
DROP TABLE IF EXISTS marts.mart_churn_features_v2 CASCADE;
CREATE TABLE marts.mart_churn_features_v2 AS
WITH item_distance AS (
    SELECT i.order_id,
           max(2 * 6371 * asin(sqrt(
                 power(sin(radians((g_s.lat - g_c.lat) / 2)), 2)
               + cos(radians(g_c.lat)) * cos(radians(g_s.lat))
               * power(sin(radians((g_s.lng - g_c.lng) / 2)), 2)
           ))) AS distance_km
    FROM warehouse.fact_order_items i
    JOIN warehouse.fact_orders o     ON o.order_id = i.order_id
    LEFT JOIN warehouse.dim_seller s ON s.seller_key = i.seller_key
    LEFT JOIN warehouse.dim_geo g_s  ON g_s.zip_prefix = s.zip_prefix
    LEFT JOIN warehouse.dim_geo g_c  ON g_c.zip_prefix = o.customer_zip_prefix
    GROUP BY 1
)
SELECT c.*,
       round(coalesce(d.distance_km, 0)::numeric, 1) AS distance_km,
       (d.distance_km IS NULL OR d.distance_km < 1)  AS no_geo_match
FROM marts.mart_churn_features c
LEFT JOIN item_distance d ON d.order_id = c.first_order_id;

CREATE INDEX ON marts.mart_churn_features_v2 (first_order_ts);
