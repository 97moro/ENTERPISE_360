-- Business question: which categories carry stock risk, and how much cover do they hold?
-- Stock is SYNTHETIC; units sold and revenue are REAL orders.
SELECT year_month, category_en, product_months, units_on_hand, units_sold, revenue,
       out_of_stock_pct, below_reorder_pct, months_of_cover, includes_synthetic_figures
FROM marts.mart_inventory_health
WHERE month = (SELECT max(month) FROM marts.mart_inventory_health)
ORDER BY revenue DESC;
