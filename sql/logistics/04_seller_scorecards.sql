-- Business question: which sellers carry the business, and which ones break promises?
SELECT seller_key, revenue, orders, items, categories, late_rate_pct, avg_review_score,
       revenue_rank, seller_rank_pct, cumulative_revenue_pct
FROM marts.mart_seller_performance
ORDER BY revenue_rank
LIMIT 30;
