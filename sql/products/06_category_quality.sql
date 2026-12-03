-- Business question: which categories combine high revenue with poor delivery or low scores?
SELECT category_en, revenue, revenue_share_pct, late_rate_pct, avg_delivery_days, avg_review_score
FROM marts.mart_category_performance
WHERE orders >= 300
ORDER BY late_rate_pct DESC
LIMIT 20;
