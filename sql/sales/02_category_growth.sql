-- Business question: which categories are driving the year-over-year growth?
WITH y AS (
    SELECT CASE WHEN i.date_key < DATE '2018-01-01' THEN '2017' ELSE '2018' END AS yr,
           i.category_en, sum(i.price) AS revenue
    FROM warehouse.fact_order_items i
    WHERE i.date_key >= DATE '2017-01-01' AND i.date_key < DATE '2018-09-01'
    GROUP BY 1, 2
), p AS (
    SELECT category_en,
           sum(revenue) FILTER (WHERE yr = '2017') AS rev_2017,
           sum(revenue) FILTER (WHERE yr = '2018') AS rev_2018
    FROM y GROUP BY 1
)
SELECT category_en,
       round(rev_2017, 2) AS revenue_2017,
       round(rev_2018, 2) AS revenue_2018,
       round(rev_2018 - coalesce(rev_2017, 0), 2) AS absolute_growth,
       round(100.0 * (rev_2018 - rev_2017) / nullif(rev_2017, 0), 1) AS growth_pct
FROM p
WHERE rev_2017 > 50000
ORDER BY absolute_growth DESC
LIMIT 20;
