-- Business question: how do the headline KPIs move month by month (executive dashboard feed)?
SELECT m.year_month, m.orders, m.revenue, m.avg_order_value,
       d.late_pct, d.avg_delivery_days, d.avg_review_score
FROM marts.mart_monthly_revenue m
LEFT JOIN marts.mart_delivery_performance d ON d.year_month = m.year_month
ORDER BY m.month_start;
