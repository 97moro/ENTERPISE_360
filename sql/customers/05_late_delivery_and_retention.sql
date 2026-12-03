-- Business question: does a late first delivery cost us the second purchase?
WITH first_order AS (
    SELECT DISTINCT ON (customer_key)
           customer_key, order_id, purchase_ts, is_late, review_score
    FROM warehouse.fact_orders
    WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-03-01'
    ORDER BY customer_key, purchase_ts
),
repeat AS (
    SELECT f.customer_key,
           f.is_late,
           f.review_score,
           EXISTS (
               SELECT 1 FROM warehouse.fact_orders o
               WHERE o.customer_key = f.customer_key AND o.purchase_ts > f.purchase_ts
           ) AS came_back
    FROM first_order f
    WHERE f.is_late IS NOT NULL
)
SELECT CASE WHEN is_late THEN 'first order late' ELSE 'first order on time' END AS cohort,
       count(*) AS customers,
       count(*) FILTER (WHERE came_back) AS repeat_customers,
       round(100.0 * count(*) FILTER (WHERE came_back) / count(*), 2) AS repeat_rate_pct,
       round(avg(review_score), 2) AS avg_first_review
FROM repeat
GROUP BY 1 ORDER BY 1;
