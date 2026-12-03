-- Business question: which categories actually make money?
-- NOTE: unit costs are SYNTHETIC assumptions, revenue is real.
SELECT category_en,
       round(sum(revenue), 2) AS revenue,
       round(sum(cogs_synthetic), 2) AS cogs_synthetic,
       round(sum(gross_profit), 2) AS gross_profit,
       round(100.0 * sum(gross_profit) / nullif(sum(revenue), 0), 2) AS gross_margin_pct,
       sum(returns_count) AS returns_count,
       round(sum(net_profit), 2) AS net_profit
FROM marts.mart_product_profitability
GROUP BY 1
HAVING sum(revenue) > 50000
ORDER BY gross_profit DESC;
