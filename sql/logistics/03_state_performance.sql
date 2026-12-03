-- Business question: where is delivery risk concentrated geographically?
SELECT state, revenue, revenue_share_pct, orders, late_rate_pct, avg_delivery_days,
       freight_share_pct, avg_review_score
FROM marts.mart_state_performance
ORDER BY late_rate_pct DESC;
