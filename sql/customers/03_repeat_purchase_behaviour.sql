-- Business question: how long does a second purchase take, and how rare is it?
SELECT frequency AS orders_per_customer,
       count(*) AS customers,
       round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS customer_share_pct,
       round(avg(monetary), 2) AS avg_lifetime_revenue
FROM marts.mart_customer_features
GROUP BY 1 ORDER BY 1
LIMIT 12;
