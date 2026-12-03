-- Business question: which carrier promise fails against real delivery outcomes?
-- Carrier terms are SYNTHETIC (Olist records no carrier). Outcomes are REAL.
SELECT carrier_name, service_level, on_time_target_pct,
       count(*)                                   AS states,
       sum(delivered_orders)                      AS delivered_orders,
       round(avg(on_time_pct), 2)                 AS avg_on_time_pct,
       round(avg(on_time_gap_vs_target_pp), 2)    AS avg_gap_vs_target_pp,
       count(*) FILTER (WHERE status = 'below target') AS states_below_target,
       round(avg(avg_delivery_days), 2)           AS avg_delivery_days,
       round(avg(avg_days_vs_promised_max), 2)    AS avg_days_vs_promised_max
FROM marts.mart_carrier_performance
GROUP BY 1, 2, 3
ORDER BY carrier_name, service_level;
