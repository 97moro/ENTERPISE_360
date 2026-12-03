-- Business question: how is each month's ledger built, and where is the cost?
-- SYNTHETIC ledger. Revenue entries reconcile to the real delivered order value.
SELECT to_char(date_trunc('month', entry_date), 'YYYY-MM') AS year_month,
       entry_type,
       count(*)                       AS entries,
       round(sum(amount_brl), 2)      AS amount_brl,
       round(avg(amount_brl), 2)      AS avg_amount_brl,
       count(*) FILTER (WHERE amount_brl IS NULL) AS entries_without_amount
FROM warehouse.fact_finance_ledger
GROUP BY 1, 2
ORDER BY 1, 2;
