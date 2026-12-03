-- Business question: which products are at or below their reorder point in the
-- latest month, and how much revenue do they represent?
-- SYNTHETIC stock levels against REAL product revenue.
WITH latest AS (SELECT max(month) AS m FROM warehouse.fact_inventory_monthly)
SELECT i.product_key,
       coalesce(p.category_en, 'uncategorised') AS category_en,
       i.seller_key,
       i.stock_on_hand_qty,
       i.reorder_point_qty,
       i.safety_stock_qty,
       i.stock_status,
       coalesce(rev.revenue_12m, 0) AS revenue_last_12_months
FROM warehouse.fact_inventory_monthly i
CROSS JOIN latest
LEFT JOIN warehouse.dim_product p ON p.product_key = i.product_key
LEFT JOIN (
    SELECT product_key, round(sum(price), 2) AS revenue_12m
    FROM warehouse.fact_order_items
    WHERE date_key >= DATE '2017-09-01' AND date_key < DATE '2018-09-01'
    GROUP BY 1
) rev ON rev.product_key = i.product_key
WHERE i.month = latest.m
  AND i.stock_on_hand_qty <= i.reorder_point_qty
ORDER BY revenue_last_12_months DESC
LIMIT 200;
