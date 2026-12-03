-- Business question: where in the fulfilment chain is time lost?
SELECT to_char(date_trunc('month', purchase_ts), 'YYYY-MM') AS year_month,
       round(avg(extract(epoch FROM (approved_ts - purchase_ts)) / 3600.0), 1) AS hours_to_approval,
       round(avg(extract(epoch FROM (shipped_ts - approved_ts)) / 86400.0), 1) AS days_approval_to_carrier,
       round(avg(extract(epoch FROM (delivered_ts - shipped_ts)) / 86400.0), 1) AS days_carrier_to_customer,
       round(avg(delivery_days), 1) AS days_total
FROM warehouse.fact_orders
WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
  AND approved_ts IS NOT NULL AND shipped_ts IS NOT NULL AND delivered_ts IS NOT NULL
GROUP BY 1 ORDER BY 1;
