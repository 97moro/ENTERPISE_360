-- Business question: how much of the order book never reaches the customer?
SELECT order_status, orders, order_share_pct, product_revenue, revenue_share_pct
FROM marts.mart_order_status
ORDER BY orders DESC;
