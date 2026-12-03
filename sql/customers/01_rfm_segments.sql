-- Business question: which customer segments exist and what is each worth?
SELECT segment,
       count(*) AS customers,
       round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS customer_share_pct,
       round(sum(monetary), 2) AS revenue,
       round(100.0 * sum(monetary) / sum(sum(monetary)) OVER (), 2) AS revenue_share_pct,
       round(avg(frequency), 2) AS avg_orders,
       round(avg(monetary), 2) AS avg_revenue,
       round(avg(recency_days), 0) AS avg_recency_days
FROM marts.mart_customer_rfm
GROUP BY 1 ORDER BY revenue DESC;
