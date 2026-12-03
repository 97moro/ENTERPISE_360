-- Business question: which individual products earn the most, and are they healthy?
SELECT product_key, category_en, revenue, units_sold, orders, avg_price,
       avg_review_score, late_rate_pct, revenue_rank, cumulative_revenue_pct
FROM marts.mart_product_performance
ORDER BY revenue_rank
LIMIT 25;
