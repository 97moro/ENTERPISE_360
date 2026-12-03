-- Business question: if a customer buys twice, how soon is the second order?
SELECT width_bucket(days_to_second_order, 0, 365, 12) AS bucket_30d,
       count(*) AS customers,
       round(avg(days_to_second_order), 1) AS avg_days
FROM marts.mart_customer_features
WHERE days_to_second_order IS NOT NULL
GROUP BY 1 ORDER BY 1;
