-- Business question: how early or late do orders actually land against the promise?
SELECT least(greatest(days_vs_estimate, -20), 20) AS days_vs_estimate_clipped,
       count(*) AS orders,
       round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS share_pct
FROM warehouse.fact_orders
WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
  AND days_vs_estimate IS NOT NULL
GROUP BY 1 ORDER BY 1;
