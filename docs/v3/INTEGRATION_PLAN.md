# INTEGRATION PLAN - ENTERPRISE 360 V3

Order of work follows the V3 brief: audit first, plan second, integrate third.
This document is the plan as executed, including the decisions taken where the
two projects disagreed.

## Phase 1 - Comparative audit (done before any integration)

Deliverables: `COMPARATIVE_ARCHITECTURE.md`, `COMPONENT_SELECTION_MATRIX.md`,
`INTEGRATION_PLAN.md` (this file), `DUPLICATION_REPORT.md`.
Both codebases were unpacked and read; Project B was re-executed to have a
verified baseline before anything was changed.

## Phase 2 - Data and financial intelligence

Investigated Project A's six synthetic datasets and asked, for each: does it
join to the real data, does it duplicate something V2 already has, and does it
change any headline number?

| Table | Verdict |
|---|---|
| finance ledger (483,015 rows) | integrated. 100% of rows join to a real order; revenue entries equal real delivered order value |
| inventory (374,782 rows) | integrated. 100% of rows join to a real product |
| carrier SLA (216 rows) | integrated as a documented what-if (Olist records no carrier) |
| warehouse hubs (6 rows) | integrated as a memo line, never subtracted from profit |
| product cost (32,951 rows) | not integrated: V2 already has the same grain, wired into three queries |
| marketing spend (130 rows) | not integrated: V2's has the same grain and is wired into ROAS |

Real/synthetic separation is enforced structurally, not by convention: a
`warehouse.synthetic_data_register` table lists all seven synthetic tables with
grain, origin, seed and row count; every mart that touches one carries
`includes_synthetic_figures = true`; the Data Quality Centre reports the
register; and no synthetic row enters a real fact table.

## Phase 3 - Architecture integration

V2's stack retained in full (PostgreSQL, warehouse, SQL library, Python modules,
model registry, validation framework, FastAPI, Streamlit, Docker). Project A's
tables arrive through the same loader, staging -> warehouse, with their own SQL
files (`database/staging/03_synthetic_project_a.sql`,
`database/warehouse/05_synthetic_project_a.sql`) so the provenance of every
table is visible in the codebase.

## Phase 4 - Advanced analytics

New marts: `mart_financial_pnl`, `mart_inventory_health`,
`mart_carrier_performance`, `mart_data_quality`, `mart_metric_bridge`.
New queries: finance/07-08, inventory/01-02, logistics/07, data_quality/01.
Existing analytics (customer, sales, product, delivery, forecasting) untouched.

## Phase 5 - Machine learning

No model was imported from Project A and no new model was promoted. V2's six
models and their honest evaluations stand, including the ones that failed their
baselines. Adding a model because Project A had one would have been exactly the
"promote weak models to increase the count" failure the brief warns against.

## Phase 6 - Client experience

Streamlit: 11 pages (was 10). New Inventory intelligence page; Financial
intelligence gains the ledger P&L; Data quality gains the V3 scorecard and the
synthetic register.
Power BI: a full PBIP project, 8 pages, 29 tables, 22 measures
(`docs/v3/POWERBI_V3_GUIDE.md`).

## Phase 7 - Testing

53 tests, all passing: 38 carried from V2 (still green after the integration) and
15 new ones covering the imported tables, the P&L arithmetic, the metric bridge,
the intelligence marts and the PBIP structure.

## Decisions where the projects disagreed

**1. Company name: Aurora Commerce Group (V2) kept; Atlas Retail Group retired.**
V2's documents, model cards, deck and dashboard are all written around Aurora.
Renaming is a one-line change in `src/utils/config.py` (`COMPANY["name"]`) plus a
find-and-replace in docs, so the choice is reversible; it is recorded here rather
than scattered through the codebase.

**2. GMV: both definitions kept, each named explicitly.**
V2 calls `SUM(price + freight)` GMV; Project A calls `SUM(price)` on delivered and
shipped orders GMV. V3 keeps V2's definition as the default (all V2 marts and
measures use it) and adds `Product Revenue` as the price-only metric. A new
`marts.mart_metric_bridge` computes every definition on the same data so the two
numbers can be explained rather than argued about. See `METRIC_DICTIONARY.md`.

**3. Design direction: V2's palette kept.**
V2 already uses deep navy #0b2b33, emerald #0f9d76, teal #14b8a6 and ivory
#faf8f3, which is what the Power BI brief asked for. Project A's navy #0F2B46
with electric blue #2563EB is retired to avoid two visual identities.

**4. Two synthetic cost models: both kept, labelled differently.**
V2's cost model (product unit cost + marketing + returns) gives a 31.64% gross
margin; Project A's ledger gives 40.57% gross margin and a 3.14% operating margin
because it also charges shipping, marketplace fee and tax. They are not
reconcilable and are not presented as one number. The Financial intelligence page
shows V2's contribution model first, then the ledger P&L under its own heading.

**5. Hub operating cost excluded from profit.**
Project A's six synthetic hubs cost R$705,000 a month, more than the ledger's
gross profit in 23 of 25 months. Olist sellers fulfil their own orders, so
charging hub cost against this P&L would invent a cost structure the business
does not have. It is shown as a memo column and flagged in the Data Quality
Centre ("months where synthetic hub opex exceeds gross profit": 23).
