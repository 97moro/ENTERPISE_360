# COMPONENT SELECTION MATRIX

Decision rule from the V3 brief: keep V2 as the foundation, integrate only
components from Project A that are verified better or genuinely missing, and
never merge whole directories.

| Component | Source kept | Decision | Evidence / reason |
|---|---|---|---|
| Warehouse engine and schema | B | **keep** | Postgres built and queried here in 13 s, 22 tables, 0 failed checks. A's SQLite schema was never exercised against Postgres |
| Ingestion / loader | B | **keep, extended** | One command rebuilds staging -> warehouse; extended for 4 imported tables |
| Analysis window | B | **keep** | B's 2017-01..2018-08 window is documented and excludes the truncated tail. A's full window is kept only in the bridge for comparability |
| SQL library | B | **keep, extended** | B's 34 queries all execute; A's 15 include finance/inventory concepts B lacked, ported as 6 new queries (40 total) |
| Notebooks | B | **keep** | B's notebooks re-run under the validation layer; A's 13 notebooks are mostly narrative (46 code cells, 32 outputs) |
| ML models | B | **keep** | B compares every model to a baseline and documents weak results (churn AUC 0.588, CLV vs zero baseline). A's single-holdout models were not imported |
| Model registry and cards | B | **keep** | `models/registry.json` + per-model cards; A has no registry |
| Synthetic product cost | B | **keep** | B's cost model is wired into 3 SQL queries and the financial marts; A's `syn_product_cost` duplicates the grain |
| Synthetic marketing spend | B | **keep** | B's is wired into ROAS; A's adds `attributed_orders` but starts at 2016-09 and duplicates the grain |
| Synthetic returns | B | **keep** | Same grain; A models returns inside its ledger instead |
| Synthetic **inventory** | A | **integrate** | Missing from B. 374,782 rows, 26 months, 32,951 products, 100% join to `dim_product` |
| Synthetic **finance ledger** | A | **integrate** | Missing from B. 483,015 rows, order-level revenue/COGS/shipping/fee/tax/refund; revenue reconciles to real delivered order value (R$13,221,498.11) |
| Synthetic **carrier SLA** | A | **integrate** | Missing from B. 216 rows (4 carriers x 2 service levels x 27 states), used as a documented what-if |
| Synthetic **warehouse hubs** | A | **integrate** | Missing from B. 6 hubs with capacity and monthly operating cost, kept as a memo line only |
| BI marts | B | **keep, extended** | B's 25 marts + 5 new V3 marts (P&L, inventory, carrier, data quality, metric bridge) = 30 |
| Dashboard specs | B | **keep, extended** | B's 8 page specs and DAX library drive the PBIP; A's 7 specs are folded in as page content, not as separate documents |
| DAX measure library | B | **keep, extended** | 40+ measures, now with P&L, inventory, carrier and quality measures |
| Theme | B | **keep** | B's navy/emerald/teal/ivory palette already matches the emerald/turquoise brief. A's navy + electric blue is retired |
| Streamlit app | B | **keep, extended** | 10 pages -> 11: new Inventory intelligence page, ledger P&L on Financial, scorecard on Data quality |
| FastAPI service | B | **keep** | Parameterised queries, key option, whitelisted export (A's has no API security notes) |
| Docker / deployment | B | **keep** | A has none |
| Tests | B | **keep, extended** | 38 -> 66: includes 15 new tests for the imported tables, marts, bridge and PBIP structure |
| Documentation | B | **keep, extended** | B's audit/validation/operations docs plus the V3 set in `docs/v3/` |
| Company frame | B | **keep** | "Aurora Commerce Group". A's "Atlas Retail Group" retired (see INTEGRATION_PLAN, decision 1) |
| Client deck | B | **keep** | `presentation/ENTERPRISE_360_V2_DECK.pptx`; not rebuilt for V3 (untested change, documented) |

Nothing from Project A was merged wholesale: 4 tables and 6 query concepts came
across, and every other A component was retired with a stated reason.
