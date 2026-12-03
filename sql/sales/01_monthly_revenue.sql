-- Business question: how is revenue trending, and is growth accelerating or fading?
SELECT year_month, revenue, gmv, orders, customers, avg_order_value,
       mom_growth_pct, yoy_growth_pct
FROM marts.mart_monthly_revenue
ORDER BY month_start;
