# Power BI implementation guide (V2)

A `.pbix` cannot be built or opened in this environment, so this project ships
everything needed to assemble one in about an hour, plus a validation step that
catches the class of mistake that broke V1 (a relationship pointing at a column
the export never wrote).

Regenerate the datasets:

```bash
make powerbi        # -> data/processed/powerbi/*.csv + manifest.json
```

## 1. What gets exported

`data/processed/powerbi/` contains the star schema, the marts used by the
dashboard, and four model-output tables:

| File | Grain | Rows |
|---|---|---|
| `dim_date.csv` | one day | 1,096 |
| `dim_customer.csv` | one person (`customer_unique_id`) | 96,096 |
| `dim_product.csv` | one product | 32,951 |
| `dim_seller.csv` | one seller | 3,095 |
| `dim_geo.csv` | one zip prefix (median point) | 19,015 |
| `fact_orders.csv` | one order | 99,441 |
| `fact_order_items.csv` | one order line | 112,650 |
| `mart_monthly_revenue.csv` | one month | 20 |
| `mart_category_performance.csv` | one category | 71 |
| `mart_state_performance.csv` | one state | 27 |
| `mart_customer_rfm.csv` | one customer | 95,774 |
| `mart_cohort_retention.csv` | cohort × month offset | — |
| `mart_delivery_performance.csv` | one month | 20 |
| `mart_financial_monthly.csv` | one month (synthetic costs) | 20 |
| `mart_product_performance.csv` | one product | 32,951 |
| `mart_seller_performance.csv` | one seller | 3,095 |
| `mart_demand_series.csv` | category × week | — |
| `fact_delivery_risk_scores.csv` | scored order (out-of-time) | 25,794 |
| `fact_sales_forecast_holdout.csv` | forecast week | 12 |
| `mart_customer_value_scores.csv` | scored customer | 7,406 |
| `mart_demand_forecast_scores.csv` | category | 10 |

Row counts come from `manifest.json`, which is generated at export time - not
typed into this document. (V1's spec had stale counts for `dim_date` and
`dim_customer`; this file is generated from the data instead.)

## 2. Model

Import each CSV as a table. Then create these relationships exactly as listed in
`data/processed/powerbi/relationships.csv` (single direction, many-to-one):

| From | To |
|---|---|
| `fact_orders[customer_key]` | `dim_customer[customer_key]` |
| `fact_orders[date_key]` | `dim_date[date_key]` |
| `fact_orders[customer_zip_prefix]` | `dim_geo[zip_prefix]` |
| `fact_order_items[order_id]` | `fact_orders[order_id]` |
| `fact_order_items[product_key]` | `dim_product[product_key]` |
| `fact_order_items[seller_key]` | `dim_seller[seller_key]` |
| `fact_order_items[date_key]` | `dim_date[date_key]` |

Mark `dim_date` as the date table (`dim_date[date_key]`), sort
`dim_date[month_label]` by `dim_date[date_key]`, and hide every `*_key` column
from report view.

The export script validates each endpoint against the written columns and fails
if one is missing. That is the check V1 lacked.

## 3. Measures

Paste `powerbi/dax/measures.dax` (7 blocks: revenue, delivery, customers, time
intelligence, financial, predictive, display helpers). Every measure that touches
cost, marketing or returns carries `(synthetic)` in its name - keep it, it is the
label that keeps the report honest.

## 4. Theme

Import `powerbi/theme/aurora_theme.json` (View → Themes → Browse). It sets the
same palette as the static dashboard and the Streamlit app: navy `#0B2B33`,
emerald `#0F9D76`, teal `#14B8A6`, gold `#C9A227`, red `#B3423F`, ivory `#FAF8F3`.

## 5. Pages

**P1 Executive command centre.** KPI cards: Product Revenue, GMV, Orders, AOV,
Late Rate %, Avg Review, Repeat Rate %, Revenue per Customer. Revenue line by
month with 3-month moving average. Revenue by state (filled map on `dim_geo`, or
bar if the map visual is unavailable). A text box with the three headline risks:
acquisition-only growth, late delivery, geographic concentration.

**P2 Sales performance.** Revenue + Orders combo chart; MoM/YoY growth columns;
weekday × hour matrix; category growth matrix (category × month, conditional
formatting on MoM); order status donut.

**P3 Customer intelligence.** Cohort retention matrix (`mart_cohort_retention`,
values `retention_pct`, no totals); RFM segment bar; repeat vs one-time split;
revenue concentration curve (customer rank vs cumulative %).

**P4 Product intelligence.** Pareto curve; top 20 products table with data bars;
category revenue vs late rate scatter; price band histogram from
`fact_order_items`.

**P5 Supply chain.** Late rate by state (map + bar); delivery days distribution;
on-time vs late average review; seller scorecard table with conditional
formatting on late rate and review.

**P6 Financial performance (synthetic).** Revenue vs COGS vs gross profit;
margin % trend; ROAS by channel from `mart_financial_monthly` and the marketing
spend table; returns by reason. Every visual on this page carries a "synthetic"
tag in the title or a page-level banner.

**P7 Predictive analytics.** Risk lift: `fact_delivery_risk_scores` scatter of
`proba` vs actual, plus the precision/recall cards; forecast vs actual from
`fact_sales_forecast_holdout`; demand WAPE by category from
`mart_demand_forecast_scores`; a text box stating the model verdicts (delivery
risk in production, repeat propensity and CLV experimental, sales forecaster is
a 4-week mean).

**P8 Data quality.** Row counts from `manifest.json` pasted as a table; the
reconciliation result (`reports/validation/RECONCILIATION.md` → 22 checks, 0
failures) and the leakage check result. This page is what a technical client
asks for first.

## 6. Refresh

Point every CSV at a folder connector. `make powerbi` rewrites the folder, then
Refresh. Nothing in the model needs manual steps.

## 7. What is deliberately absent

* No live model scoring inside Power BI. The scores are exported once by the
  Python training scripts; scoring new orders belongs to the API
  (`/delivery/score/{order_id}`) or a scheduled job.
* No writeback, no row-level security. If the report is published to a client,
  RLS by state is a one-measure addition (`USERPRINCIPALNAME()` mapping), and is
  left to the deployment that needs it.
