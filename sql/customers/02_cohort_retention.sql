-- Business question: do acquired customers come back in later months?
SELECT cohort, cohort_size, month_offset, active_customers, retention_pct
FROM marts.mart_cohort_retention
ORDER BY cohort, month_offset;
