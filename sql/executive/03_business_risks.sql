-- Business question: what would hurt the business most if it went wrong tomorrow?
WITH seller_conc AS (
    SELECT round(100.0 * sum(revenue) FILTER (WHERE seller_rank_pct <= 10) / sum(revenue), 2) AS top10_seller_revenue_pct
    FROM marts.mart_seller_performance
),
cat_conc AS (
    SELECT round(100.0 * sum(revenue) FILTER (WHERE category_rank <= 3) / sum(revenue), 2) AS top3_category_revenue_pct
    FROM (SELECT revenue, row_number() OVER (ORDER BY revenue DESC) AS category_rank
          FROM marts.mart_category_performance) c
),
ops AS (
    SELECT late_delivery_rate_pct, repeat_customer_rate_pct FROM marts.mart_executive_kpis
),
ret AS (
    SELECT round(100.0 * count(*) / (SELECT count(*) FROM warehouse.fact_order_items
            WHERE date_key >= DATE '2017-01-01' AND date_key < DATE '2018-09-01'), 2) AS returns_rate_pct
    FROM warehouse.fact_returns
)
SELECT seller_conc.top10_seller_revenue_pct,
       cat_conc.top3_category_revenue_pct,
       ops.late_delivery_rate_pct,
       ops.repeat_customer_rate_pct,
       ret.returns_rate_pct
FROM seller_conc, cat_conc, ops, ret;
