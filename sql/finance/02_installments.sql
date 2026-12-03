-- Business question: do installments lift order value, and do they carry more risk?
SELECT max_installments,
       count(*) AS orders,
       round(avg(product_revenue), 2) AS avg_order_value,
       round(sum(product_revenue), 2) AS revenue,
       round(100.0 * count(*) FILTER (WHERE is_late)
             / nullif(count(*) FILTER (WHERE is_late IS NOT NULL), 0), 2) AS late_rate_pct,
       round(avg(review_score), 2) AS avg_review_score
FROM warehouse.fact_orders
WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
  AND max_installments IS NOT NULL
GROUP BY 1 HAVING count(*) >= 100
ORDER BY 1;
