-- Business question: when do customers buy, so campaigns and staffing can follow demand?
SELECT d.day_name,
       extract(isodow FROM o.purchase_ts)::int AS iso_dow,
       count(*) AS orders,
       round(sum(o.product_revenue), 2) AS revenue,
       round(avg(o.product_revenue), 2) AS avg_order_value
FROM warehouse.fact_orders o
JOIN warehouse.dim_date d ON d.date_key = o.date_key
WHERE o.purchase_ts >= TIMESTAMP '2017-01-01' AND o.purchase_ts < TIMESTAMP '2018-09-01'
GROUP BY 1, 2
ORDER BY 2;
