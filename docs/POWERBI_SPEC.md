# Power BI build specification

A `.pbix` cannot be built or validated in this environment, so this project ships the data model plus a written build spec instead. Assembling the report from here is about an hour of clicking.

## 1. Source files

`data/processed/powerbi/` (regenerate with `make powerbi`):

| File | Rows (approx) | Grain |
|---|---|---|
| `dim_customer.csv` | 95,774 | one row per customer |
| `dim_product.csv` | 32,951 | one row per product |
| `dim_seller.csv` | 3,095 | one row per seller |
| `dim_date.csv` | 1,461 | one row per day |
| `dim_geo.csv` | ~19,000 | zip-code prefix |
| `fact_orders.csv` | 99,441 | one row per order |
| `fact_order_items.csv` | 112,650 | one row per order line |
| `mart_monthly_revenue.csv` | 24 | month |
| `mart_state_performance.csv` | 27 | state |
| `mart_category_performance.csv` | 71 | category |
| `mart_customer_rfm.csv` | 95,774 | customer |
| `mart_financial_monthly.csv` | 24 | month (synthetic costs) |
| `mart_executive_kpis.csv` | 1 | KPI card set |

## 2. Relationships

Recreate these in Model view (all single-direction, one-to-many):

```
dim_customer[customer_key] 1 -> * fact_orders[customer_key]
dim_product[product_key]   1 -> * fact_order_items[product_key]
dim_seller[seller_key]     1 -> * fact_order_items[seller_key]
dim_date[date]             1 -> * fact_orders[order_date]
dim_date[date]             1 -> * fact_order_items[shipping_limit_date]
fact_orders[order_id]      1 -> * fact_order_items[order_id]
```

`relationships.json` in the same folder lists these in machine-readable form.

## 3. Core measures (DAX)

```dax
Product Revenue = SUM(fact_order_items[price])
GMV            = SUM(fact_order_items[price]) + SUM(fact_order_items[freight_value])
Orders         = DISTINCTCOUNT(fact_orders[order_id])
Customers      = DISTINCTCOUNT(fact_orders[customer_key])
AOV            = DIVIDE([Product Revenue], [Orders])
Items Sold     = COUNTROWS(fact_order_items)

Late Orders    = CALCULATE(COUNTROWS(fact_orders), fact_orders[is_late] = TRUE)
Late Rate %    = DIVIDE([Late Orders], [Orders])
Avg Delivery Days = AVERAGE(fact_orders[delivery_days])
Avg Review     = AVERAGE(fact_orders[review_score])

Repeat Customers = CALCULATE(DISTINCTCOUNT(fact_orders[customer_key]),
                             FILTER(VALUES(fact_orders[customer_key]),
                                    CALCULATE(DISTINCTCOUNT(fact_orders[order_id])) > 1))
Repeat Rate %  = DIVIDE([Repeat Customers], [Customers])

Revenue MoM %  = VAR cur = [Product Revenue]
                 VAR prev = CALCULATE([Product Revenue], DATEADD(dim_date[date], -1, MONTH))
                 RETURN DIVIDE(cur - prev, prev)
Revenue YoY %  = VAR cur = [Product Revenue]
                 VAR prev = CALCULATE([Product Revenue], SAMEPERIODLASTYEAR(dim_date[date]))
                 RETURN DIVIDE(cur - prev, prev)
```

Synthetic-cost measures must be labelled in the visual title: `Gross Margin % (synthetic COGS)` = `DIVIDE(SUM(mart_financial_monthly[gross_profit]), SUM(mart_financial_monthly[revenue]))`.

## 4. Pages

**P1 Executive** — KPI cards (Revenue, GMV, Orders, AOV, Late Rate, Avg Review, Repeat Rate); revenue line by month; revenue by state bar; a text box with the three headline risks.

**P2 Sales** — monthly revenue with MoM/YoY; category growth matrix (category × month, conditional formatting); weekday/hour heatmap from `sales__03_weekday_hour_pattern`; order status donut.

**P3 Customers** — cohort retention matrix (`mart_cohort_retention`: cohort × month_offset, values retention_pct); RFM segment bar; repeat vs one-time split; customer map by state (filled map on `dim_geo`).

**P4 Products** — Pareto curve (product rank vs cumulative revenue %); top 20 products table; category revenue vs late rate scatter; price band histogram.

**P5 Logistics** — late rate by state (map + bar); delivery days distribution; on-time vs review score; seller scorecard table with conditional formatting on late rate.

**P6 Finance (synthetic)** — monthly revenue vs COGS vs gross profit; margin % trend; channel ROAS from `syn_marketing_spend`; returns by reason. Every visual on this page carries the "synthetic" tag.

**P7 Models** — delivery-risk lift chart, churn ROC, CLV predicted-vs-actual scatter, forecast vs actual by category. Static images exported from `models/*/metrics.json` are acceptable here; the point is to show evaluation, not to re-score in Power BI.

## 5. Theme

Navy `#1f3a5f`, teal `#2a9d8f`, amber `#e9c46a`, red `#c1440e`; white background, light grey gridlines, no chart borders. Matches the static dashboard in `dashboards/executive/index.html`.

## 6. Data refresh

Point each CSV at a folder connector so the report refreshes after `make powerbi`. Nothing in the model needs manual steps beyond that.
