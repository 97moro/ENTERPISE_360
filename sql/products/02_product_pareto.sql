-- Business question: how few products produce 80% of revenue?
SELECT min(revenue_rank) AS products_for_80pct,
       (SELECT count(*) FROM marts.mart_product_performance) AS total_products,
       round(100.0 * min(revenue_rank)
             / (SELECT count(*) FROM marts.mart_product_performance), 2) AS pct_of_products
FROM marts.mart_product_performance
WHERE cumulative_revenue_pct >= 80;
