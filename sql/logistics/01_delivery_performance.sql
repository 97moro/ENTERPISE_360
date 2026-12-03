-- Business question: are we meeting the delivery promise over time?
SELECT year_month, delivered_orders, on_time_pct, late_pct, avg_delivery_days,
       median_delivery_days, avg_days_vs_estimate, avg_review_score
FROM marts.mart_delivery_performance
ORDER BY year_month;
