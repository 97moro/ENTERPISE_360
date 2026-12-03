# METRIC DICTIONARY - canonical definitions

Every number in the platform resolves to one of these definitions. Where the two
source projects used the same word for different sums, both are kept and named.

| Metric | Definition | Source | Synthetic? |
|---|---|---|---|
| Product Revenue | `SUM(fact_order_items.price)` | real | no |
| Freight Revenue | `SUM(fact_order_items.freight_value)` | real | no |
| **GMV** (default) | Product Revenue + Freight Revenue | real | no |
| Orders | distinct `order_id` | real | no |
| Customers | distinct `customer_key` (a person, not an order account) | real | no |
| AOV | Product Revenue / Orders | real | no |
| Items Sold | row count of `fact_order_items` | real | no |
| Late Rate | late delivered orders / delivered orders with a delivery date | real | no |
| Repeat Rate | customers with 2+ orders / customers with 1+ order | real | no |
| Revenue (P&L) | `SUM(fact_finance_ledger.amount_brl)` where entry_type = revenue | real (equals delivered order value) | no |
| COGS, Shipping, Marketplace Fee, Tax, Refunds | ledger entry types, sign-flipped | ledger | **yes** |
| Gross Profit | Revenue - COGS | mixed | **yes** |
| Operating Profit | Revenue - COGS - Shipping - Fee - Tax - Refunds | mixed | **yes** |
| Warehouse Opex | `SUM(dim_warehouse.operating_cost_monthly_brl)` | memo only, never subtracted | **yes** |
| Units on Hand / Out of Stock % / Months of Cover | inventory table | stock synthetic, demand real | **yes** |
| Carrier On-Time % vs Target | real delivery outcome by state against synthetic carrier terms | mixed | **yes** |

## The bridge (computed, not asserted)

From `marts.mart_metric_bridge`, recomputed on every build:

| Metric | Window | Value (BRL) |
|---|---|---|
| Product revenue, V2 analysis window | 2017-01-01 to 2018-08-31 | 13,541,712.78 |
| GMV incl freight, V2 analysis window | 2017-01-01 to 2018-08-31 | 15,786,203.57 |
| Product revenue, full data | 2016-09-04 to 2018-10-17 | 13,591,643.70 |
| GMV incl freight, full data | 2016-09-04 to 2018-10-17 | 15,843,553.24 |
| Project A GMV (delivered + shipped, price only) | full data | 13,372,225.55 |
| Project A product revenue (delivered only, ledger) | full data | 13,221,498.11 |

So: Project A's "GMV" and Project B's "GMV" differ by both definition (freight
in or out) and window (2016 and late 2018 in or out). Both are correct under
their own definition; neither is the other's number.

## Rules

1. A synthetic figure is never presented without the word SYNTHETIC or a
   `includes_synthetic_figures = true` flag next to it.
2. A figure whose cost basis is synthetic is never called "company margin".
3. Where two synthetic models disagree (V2 cost model 31.64% gross margin vs
   ledger 40.57%), both are shown with their scopes named, never averaged.
