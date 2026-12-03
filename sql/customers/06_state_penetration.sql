-- Business question: which states give us the most value per customer?
SELECT state, customers, orders, revenue,
       round(revenue / customers, 2) AS revenue_per_customer,
       round(orders::numeric / customers, 2) AS orders_per_customer,
       avg_order_value, late_rate_pct
FROM marts.mart_state_performance
ORDER BY revenue_per_customer DESC
LIMIT 15;
