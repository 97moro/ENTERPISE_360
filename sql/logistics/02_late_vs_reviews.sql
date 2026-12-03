-- Business question: what does a late delivery actually cost in satisfaction?
SELECT delivery_outcome, orders, avg_review_score, low_score_pct, five_star_pct,
       avg_delivery_days, avg_days_vs_estimate
FROM marts.mart_delivery_vs_reviews
ORDER BY delivery_outcome;
