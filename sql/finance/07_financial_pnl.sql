-- Business question: what does the business earn after cost, fees, tax and refunds?
-- Revenue is real (delivered order value). Every cost line is SYNTHETIC, imported
-- from the Project A ledger. See data/data_dictionary/synthetic_extensions.md.
SELECT year_month, revenue, cogs, gross_profit, gross_margin_pct, shipping_cost,
       marketplace_fee, tax, refunds, operating_profit, operating_margin_pct,
       warehouse_opex_monthly_synthetic, includes_synthetic_figures
FROM marts.mart_financial_pnl
ORDER BY month;
