-- Business question: what does each month contribute after cost, marketing and refunds?
-- NOTE: cogs, marketing spend and refunds are SYNTHETIC (see docs/DATA_SOURCES.md).
SELECT year_month, revenue, cogs_synthetic, gross_profit, gross_margin_pct,
       marketing_spend_synthetic, refunds_synthetic, contribution_margin,
       contribution_margin_pct, includes_synthetic_figures
FROM marts.mart_financial_monthly
ORDER BY month;
