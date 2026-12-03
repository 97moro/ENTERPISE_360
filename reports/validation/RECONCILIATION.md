# Reconciliation report - warehouse vs raw CSV

Generated: 2026-12-02T17:27:37

Every headline metric is recomputed from the raw CSV files with pandas and compared
with the PostgreSQL warehouse. This is an independent path: it shares no SQL with
the transformation layer.

Checks: **22**, failures: **0**

| Metric | Raw CSV | Warehouse | Diff | Tolerance | Status |
|---|---|---|---|---|---|
| orders_in_window | 99,092 | 99,092 | 0.0 | 0 | PASS |
| product_revenue | 13,541,712.78 | 13,541,712.78 | 0.0 | 1.0 | PASS |
| freight_revenue | 2,244,490.79 | 2,244,490.79 | 0.0 | 1.0 | PASS |
| gmv | 15,786,203.57 | 15,786,203.57 | 0.0 | 1.0 | PASS |
| item_lines | 112,279 | 112,279 | 0.0 | 0 | PASS |
| customers | 95,774 | 95,774 | 0.0 | 0 | PASS |
| avg_review_score | 4.0885 | 4.09 | 0.0015 | 0.01 | PASS |
| late_rate_pct | 8.1317 | 8.13 | 0.0017 | 0.05 | PASS |
| repeat_customer_rate_pct | 3.1063 | 3.11 | 0.0037 | 0.05 | PASS |
| top5_categories[health_beauty] | 1,253,993.86 | 1,253,993.86 | 0.0 | 1.0 | PASS |
| top5_categories[watches_gifts] | 1,201,645.44 | 1,201,645.44 | 0.0 | 1.0 | PASS |
| top5_categories[bed_bath_table] | 1,036,509.69 | 1,036,509.69 | 0.0 | 1.0 | PASS |
| top5_categories[sports_leisure] | 984,715.33 | 984,715.33 | 0.0 | 1.0 | PASS |
| top5_categories[computers_accessories] | 910,555.0 | 910,555.0 | 0.0 | 1.0 | PASS |
| top5_states[SP] | 5,188,099.23 | 5,188,099.23 | 0.0 | 1.0 | PASS |
| top5_states[RJ] | 1,812,846.22 | 1,812,846.22 | 0.0 | 1.0 | PASS |
| top5_states[MG] | 1,580,496.82 | 1,580,496.82 | 0.0 | 1.0 | PASS |
| top5_states[RS] | 746,162.4 | 746,162.4 | 0.0 | 1.0 | PASS |
| top5_states[PR] | 681,068.25 | 681,068.25 | 0.0 | 1.0 | PASS |
| monthly_revenue_sample[2017-01] | 120,312.87 | 120,312.87 | 0.0 | 1.0 | PASS |
| monthly_revenue_sample[2017-11] | 1,010,271.37 | 1,010,271.37 | 0.0 | 1.0 | PASS |
| monthly_revenue_sample[2018-08] | 854,686.33 | 854,686.33 | 0.0 | 1.0 | PASS |

## Notes

* Revenue is item price only; GMV adds freight. Both are real Olist figures.
* Late = delivered timestamp later than the promised date, on delivered orders.
* Review = latest review per order, matching `warehouse.fact_orders`.
* Repeat = a `customer_unique_id` with more than one order in the window.
