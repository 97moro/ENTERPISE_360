-- Business question: how concentrated is revenue across categories?
SELECT category_en, revenue, revenue_share_pct, cumulative_revenue_pct
FROM marts.mart_category_performance
WHERE revenue_share_pct >= 0.5
ORDER BY revenue DESC;
