-- Business question: which categories carry revenue and how well do they deliver?
SELECT category_en, revenue, revenue_share_pct, orders, items, avg_item_price,
       late_rate_pct, avg_delivery_days, avg_review_score
FROM marts.mart_category_performance
ORDER BY revenue DESC
LIMIT 25;
