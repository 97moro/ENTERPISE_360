-- Business question: what hour of day carries the most order volume?
SELECT extract(hour FROM purchase_ts)::int AS hour_of_day,
       count(*) AS orders,
       round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS order_share_pct,
       round(avg(product_revenue), 2) AS avg_order_value
FROM warehouse.fact_orders
WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
GROUP BY 1 ORDER BY 1;
