-- Business question: how do customers pay, and what does each method carry?
SELECT payment_type, orders, order_share_pct, payment_value, avg_order_value,
       avg_installments, installment_share_pct
FROM marts.mart_payment_mix
ORDER BY orders DESC;
