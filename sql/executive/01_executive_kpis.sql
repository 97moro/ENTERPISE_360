-- Business question: what are the headline numbers for the period?
SELECT product_revenue, gmv, orders, customers, avg_order_value, items_sold,
       repeat_customers, repeat_customer_rate_pct, late_delivery_rate_pct,
       avg_delivery_days, avg_review_score, freight_share_pct
FROM marts.mart_executive_kpis;
