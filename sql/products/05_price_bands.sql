-- Business question: where in the price range is demand and satisfaction strongest?
SELECT width_bucket(price, 0, 500, 10) AS price_band,
       min(price) AS band_min, max(price) AS band_max,
       count(*) AS items_sold,
       round(sum(price), 2) AS revenue,
       round(avg(review_score), 2) AS avg_review_score,
       round(100.0 * count(*) FILTER (WHERE is_late)
             / nullif(count(*) FILTER (WHERE is_late IS NOT NULL), 0), 2) AS late_rate_pct
FROM warehouse.fact_order_items
WHERE date_key >= DATE '2017-01-01' AND date_key < DATE '2018-09-01'
GROUP BY 1 ORDER BY 1;
