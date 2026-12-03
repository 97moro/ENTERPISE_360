-- Business question: where can growth come from without buying it?
WITH cat AS (
    SELECT p.category_en,
           sum(p.gross_profit) AS gross_profit,
           round(100.0 * sum(p.gross_profit) / nullif(sum(p.revenue), 0), 2) AS margin_pct,
           sum(p.revenue) AS revenue
    FROM marts.mart_product_profitability p
    GROUP BY 1
    HAVING sum(p.revenue) > 100000
),
states AS (
    SELECT * FROM (SELECT state, revenue, customers,
                          round(revenue / customers, 2) AS revenue_per_customer,
                          late_rate_pct,
                          row_number() OVER (ORDER BY revenue DESC) AS rn
                   FROM marts.mart_state_performance) s
    WHERE rn > 5 AND late_rate_pct < 10
)
SELECT (SELECT category_en FROM cat ORDER BY margin_pct DESC LIMIT 1) AS best_margin_category,
       (SELECT margin_pct FROM cat ORDER BY margin_pct DESC LIMIT 1) AS best_margin_pct,
       (SELECT count(*) FROM states) AS states_with_high_value_low_late,
       (SELECT round(avg(revenue_per_customer), 2) FROM states) AS avg_revenue_per_customer_other_states;
