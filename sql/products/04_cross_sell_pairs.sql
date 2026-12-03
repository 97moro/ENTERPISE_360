-- Business question: which categories are bought together, so we can bundle them?
WITH pairs AS (
    SELECT a.category_en AS category_a,
           b.category_en AS category_b,
           count(DISTINCT a.order_id) AS orders_together
    FROM warehouse.fact_order_items a
    JOIN warehouse.fact_order_items b
      ON b.order_id = a.order_id AND a.category_en < b.category_en
    WHERE a.date_key >= DATE '2017-01-01' AND a.date_key < DATE '2018-09-01'
    GROUP BY 1, 2
)
SELECT category_a, category_b, orders_together
FROM pairs
WHERE orders_together >= 50
ORDER BY orders_together DESC
LIMIT 20;
