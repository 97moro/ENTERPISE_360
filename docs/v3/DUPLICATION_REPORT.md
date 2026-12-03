# DUPLICATION REPORT

Everything below was found by reading both trees, not by diffing names. For each
duplicate: what it was, how close the two copies were, and what V3 did.

## 1. BI marts (6 near-duplicates)

| Project A mart | V2 equivalent | Outcome |
|---|---|---|
| mart_sales_daily (774 rows, day grain) | mart_monthly_revenue + mart_sales_series | A's retired; V2's cover the same questions at month and week grain |
| mart_customer_rfm (93,358 rows) | mart_customer_rfm (95,774 rows) | A's retired. Row difference is A's delivered-only customer filter |
| mart_product_performance (32,951) | mart_product_performance (32,787) | A's retired |
| mart_delivery_performance (96,478) | mart_delivery_performance | A's retired |
| mart_seller_performance | mart_seller_performance | A's retired |
| mart_finance_monthly (26 months) | mart_financial_monthly (20 months) | A's retired |

No A mart was copied in. Where A's mart carried a column V2 lacked, the concept
went into a new V3 mart instead (ledger P&L, inventory, carrier, quality).

## 2. Synthetic tables (2 duplicates, 4 unique)

| Grain | Project A | V2 | Outcome |
|---|---|---|---|
| product cost | 32,951 rows, `unit_cost_brl`, `supplier_cost_brl`, `margin_pct` | 32,951 rows, `unit_cost`, `gross_margin` | V2 kept (wired into 3 queries and the financial marts) |
| marketing spend | 130 months x channel, with `attributed_orders` | 100 months x channel, with `impressions`, `clicks`, `avg_cpc` | V2 kept (wired into ROAS) |
| returns | inside the ledger | own table, 2,970 rows | V2 kept |
| inventory | 374,782 rows | none | **A integrated** |
| finance ledger | 483,015 rows | none | **A integrated** |
| carrier SLA | 216 rows | none | **A integrated** |
| warehouse hubs | 6 rows | none | **A integrated** |

## 3. Machine learning (6 models duplicated)

Both projects train churn, segmentation, CLV, delivery risk, sales forecast and
demand forecast on the same Olist data. V2's versions carry expanding-window CV,
rolling-origin forecast evaluation, calibration, lift, leakage checks and model
cards, and they document their own failures. Project A's use a single holdout.
**Nothing imported.** Two independent sets of models on the same data would be
two answers to one question.

## 4. SQL library (15 vs 34 queries)

Roughly ten of A's fifteen queries answer questions V2 already answers
(revenue by month, category performance, Pareto, seller scorecards, payment mix,
delivery performance, RFM). The genuinely unique ones were finance (P&L, ledger
composition) and inventory (stock health, reorder alerts) plus carrier terms.
Those five concepts became six new V3 queries. The rest were retired.

## 5. Dashboard specs (7 vs 8 pages)

A's seven specs (Executive, Sales, Customer, Finance, Products, Supply Chain,
Predictive) map almost one-to-one onto V2's eight page specs. Keeping both would
have produced two competing page designs. V2's specs and DAX library are the
single source; A's content is folded in through the new pages.

## 6. Narrative and docs

Two READMEs, two DATA_SOURCES, two business-requirements documents, two
architecture documents, two fictional companies. V2's set is kept and extended;
Project A's documents were not copied into the repo. Anything worth preserving
from A (its synthetic-data design rules, its known-limitations list) is quoted in
`data/synthetic/PROVENANCE.md` and in the validation report.

## 7. Metric definitions (the expensive duplicate)

The same word, "GMV", meant two different sums in the two projects
(13,372,225.55 vs 15,786,203.57 on the same data). Left alone, every downstream
comparison would have been wrong. Resolved by an explicit dictionary plus a
computed bridge (`marts.mart_metric_bridge`), not by picking one silently.
