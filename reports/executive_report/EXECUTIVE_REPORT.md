# Aurora Commerce Group — Executive Report

**Fictional client frame. Real transaction data.**
Aurora Commerce Group is a fictional marketplace used as the business frame for this analysis. Every transaction-level figure below is computed from the public Olist Brazilian e-commerce dataset (99,092 orders, September 2016 to October 2018). Only the cost, marketing-spend and returns figures are synthetic, and they are labelled as such wherever they appear.

ENTERPRISE 360 · Data period: 2016-09 to 2018-10 · Currency: BRL (R$)

---

## 1. The business in one page

| Metric | Value |
|---|---|
| Product revenue | R$ 13,541,712.78 |
| GMV (incl. freight) | R$ 15,786,203.57 |
| Orders | 99,092 |
| Customers | 95,774 |
| Average order value | R$ 136.66 |
| Items sold | 112,279 |
| Repeat customer rate | 3.11% |
| Late delivery rate | 8.13% |
| Average delivery time | 12.48 days |
| Average review score | 4.09 / 5 |
| Freight as share of GMV | 14.22% |

The marketplace is large, growing through 2017, and structurally fragile in three places: it depends on a handful of sellers and one state, it loses almost every customer after the first order, and its delivery promise is set too tight for a third of the country.

![Monthly revenue](../figures/01_monthly_revenue.png)

## 2. Five findings that matter

### 2.1 Growth is real but concentrated
Revenue peaks in November 2017 (Black Friday) and never returns to that level in the same year-over-year shape. Sao Paulo alone is **38.4% of revenue**; the top three states are 62%. Any logistics or pricing shock in the Southeast moves the whole P&L.

![Revenue by state](../figures/02_revenue_by_state.png)

### 2.2 Retention, not acquisition, is the binding constraint
**96.9% of customers never place a second order.** Cohort curves fall to a fraction of a percent within three months. The marketplace behaves like a catalogue business with a very long tail of one-time buyers, not like a subscription or loyalty business.

This is the single most important fact in the analysis, because it caps what CRM, loyalty and CLV programmes can return. The realistic goal is not "increase repeat rate to 20%", it is "move the 3.11% to 5% and stop paying acquisition costs twice for the same customer".

### 2.3 Delivery is the product
Late orders average roughly **two review points lower** than on-time orders. The late rate is 8.13% nationally but ranges from **5.9% in Sao Paulo (8.7 days)** to **24.0% in Alagoas (24.5 days)**. The promised delivery date is systematically optimistic outside the South/Southeast: the median order arrives days *before* its estimate in SP and *after* it in the North/Northeast.

The cheapest available intervention is not a new carrier contract. It is setting state-level promised dates from observed transit times, which costs nothing and removes most of the "late" flag that drives the low review scores.

![Late rate by state](../figures/04_late_rate_by_state.png)

### 2.4 Catalogue revenue is long-tailed, and that is fine
**25.87% of products generate 80% of revenue.** Health & beauty, watches/gifts and bed/bath are the top three categories at 25.8% combined. There is no case for pruning the tail: it carries the assortment breadth that makes the marketplace a destination, at low inventory risk.

![Revenue by category](../figures/03_revenue_by_category.png)

### 2.5 Seller concentration is a key-account problem
The top **10% of sellers produce 67.4% of revenue**. Seller-level late rates differ by more than 20 percentage points among sellers shipping comparable volumes, so fulfilment performance is partly a seller-management problem, not only a carrier problem.

## 3. What the models say, honestly

| Model | Result | Verdict |
|---|---|---|
| Delivery risk (order-level) | AUC 0.738, top-10% precision 18.4%, lift 2.96x | **Usable.** Prioritises which orders to expedite or proactively message. |
| Demand forecast (category, monthly) | Median WAPE 39.6% vs 43.9% seasonal-naive; beats baseline in 9/10 categories | **Modest win.** Useful for category-level planning, not for SKU replenishment. |
| Total revenue forecast | WAPE 28.9% vs 20.4% naive | **Model loses.** Do not use; keep the naive seasonal baseline. |
| Customer segmentation | Silhouette optimum k=2 (0.71); forced k=5 for readability | **Descriptive only.** The population is bimodal: one-timers vs repeaters. |
| Churn propensity (180-day) | AUC 0.569, lift 1.55x | **Weak.** Reported as weak. Ranking aid at best; do not budget against it. |
| CLV (180-day) | MAE 7.96 vs 126 naive, R² 0.0016 | **Ranking only.** Explains almost none of the variance. |

Two of six models are strong enough to put in front of an operations team today (delivery risk, category demand). The rest are honest experiments whose value is the negative result: with this data, repeat-purchase behaviour is close to unpredictable from first-order features, and that is a finding, not a failure of effort.

## 4. Recommendations, ranked by cost to implement

1. **Set promised delivery dates per state from observed transit times** (cheap, immediate). Removes most of the 8.13% late flag outside the Southeast, which is where the review damage concentrates.
2. **Run delivery-risk scoring on open orders** (cheap, one model). Flag the top decile at purchase time and either expedite or send a proactive delay message. The model catches 29.6% of late orders in 10% of volume.
3. **Key-account programme for the top 10% of sellers** (medium). Contract on late-rate SLAs, not just GMV; the concentration means a handful of conversations move the national number.
4. **Reactivation campaign against the 42,315 "Hibernating" customers** (medium). This is the only segment large enough to matter, and it needs a discount-led test, not a loyalty scheme.
5. **Do not build a churn or CLV programme yet** (a saving). The models do not support it; a simple "second order within 90 days" rule performs about as well as the model.

## 5. Limitations you should know before presenting this

- **Repeat purchase is degenerate.** 97% one-time buyers means churn, retention and CLV all describe the same small group. Treat those three sections as descriptive.
- **No cost, margin or marketing data exists in the source.** Gross margin, marketing spend, ROAS and returns are synthetic (seed 360360, reproducible, flagged `includes_synthetic_figures` in every mart). Do not quote a margin figure to anyone as fact.
- **No inventory, no traffic, no competitor data.** Conversion, stockouts and share cannot be analysed.
- **Two years of data, with a thin 2016.** Year-over-year comparisons are only meaningful for 2017 vs 2018 and the 2018 window ends in August.
- **Power BI.** The `.pbix` file is not included because it cannot be built or validated here. `data/processed/powerbi/` contains the model-ready CSVs plus a relationships spec so the report can be assembled in an hour.

## 6. Where the numbers come from

Every figure in this report traces to a named query in `sql/` or a mart in `database/marts/`. The full evidence trail:

- `data/processed/query_results/` — the 34 library queries, exported to CSV
- `docs/FINDINGS.md` — finding-by-finding detail with the SQL behind each number
- `notebooks/` — 13 executed notebooks reproducing each section
- `reports/figures/` — the charts in this report, regenerated by `src/visualization/make_charts.py`
