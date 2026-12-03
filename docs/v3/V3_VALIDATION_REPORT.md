# V3 VALIDATION REPORT

Build environment: Linux, Python 3.10, PostgreSQL from the bundled `pgserver`
package, pandas 2.3.3, scikit-learn 1.7.2, pyarrow 25.0.1, streamlit 1.65,
fastapi 0.162. No Power BI Desktop, no Docker, no Windows.

## Verified in this environment

| # | What | Evidence |
|---|---|---|
| 1 | Raw Olist data re-downloaded and re-loaded | 9 files; staging row counts 99,441 / 112,650 / 103,886 / 99,224 / 99,441 / 32,951 / 3,095 / 1,000,163 / 71 |
| 2 | Warehouse rebuilt from scratch | 22 tables, 13.3 s, no errors |
| 3 | Project A tables imported exactly | inventory 374,782; ledger 483,015; carrier SLA 216; hubs 6 - identical to Project A's files |
| 4 | Every imported row joins to real data | inventory 374,782/374,782 to `dim_product`; ledger 483,015/483,015 to `fact_orders` |
| 5 | 30 marts built | `python -m src.transformation.build_marts`, 8.7 s |
| 6 | 40 SQL queries executed and exported | `python -m src.analytics.run_sql_library`, 40/40 non-empty, 2.7 s |
| 7 | Reconciliation | `python -m src.validation.reconcile_metrics`: 22 checks, 0 failures |
| 8 | Tests | `python -m unittest discover -s tests`: 66 test functions in `tests/` today, 15 of them new in V3 |
| 9 | Metric bridge | reproduces 13,541,712.78 / 15,786,203.57 / 13,372,225.55 / 13,221,498.11 to the cent |
| 10 | P&L arithmetic | revenue - cogs - shipping - fee - tax - refunds = operating profit, checked row by row in a test |
| 11 | PBIP structure | 29 tables, 22 measures, 8 pages, 44 visuals; every visual reference resolves to an exported column or a defined measure (test) |
| 12 | Synthetic separation | 7 tables in `warehouse.synthetic_data_register`, every synthetic mart flagged |

## Not verified here - stated plainly

| # | What | Why | What to check on your side |
|---|---|---|---|
| 1 | **The PBIP opens in Power BI Desktop** | No Desktop, no Windows in this environment. The model is TMDL text and the report uses the legacy `report.json` layout | Open `powerbi/ENTERPRISE_360_V3/ENTERPRISE_360_V3.pbip`. If Desktop reports an error, the model still opens from `.../ENTERPRISE_360_V3.SemanticModel`; see `POWERBI_V3_GUIDE.md` for the fallback |
| 2 | Streamlit pages rendered *visually* | The app was executed headlessly (Streamlit `AppTest`) on Executive, Financial, Inventory and Data quality: 0 exceptions, metrics rendered (Orders in view 98,353; 64 tables; 4,480,560 rows). No browser was used, so layout and chart appearance were not looked at | `streamlit run application/frontend/app.py` and eyeball the new Inventory page |
| 3 | Docker image builds and runs | No Docker in this environment | `docker compose -f deploy/docker-compose.yml up` |
| 4 | Project A's own 103 tests | They need Project A's environment; not re-run | not needed: none of A's code was imported |
| 5 | Client deck | V2 deck not rebuilt for V3 | regenerate with `presentation/make_deck.py` if you want V3 numbers in it |

## Bugs found and fixed during the integration

1. **Data quality page crashed on this Postgres build.** It counted rows with
   `query_to_xml()`, which needs a server built with libxml; the bundled
   `pgserver` is not, so the page raised `FeatureNotSupported` for any user. V2's
   tests never opened that page. Fixed by counting in Python; the page now renders
   (64 tables, 4,480,560 rows across staging, warehouse and marts).
2. **Loader hard-coded `SQL_FILES[:3]`** for the staging phase, so adding a fourth
   staging file silently ran it in the warehouse phase. Replaced with an explicit
   `STAGING_SQL_COUNT`.
3. **Power BI export had a relationship to a table it never exported**
   (`fact_inventory_monthly`). Removed; the export now validates clean.

## Known limitations carried forward (visible in the Data Quality Centre)

1. **Two delivered orders have no delivery timestamp** in the warehouse, so the
   ledger's delivered revenue exceeds the warehouse's by R$603.00.
2. **164 refund entries in the imported ledger have no amount.** They are counted
   and reported, not silently zeroed.
3. **303 orders where items and payments differ by more than R$0.01** (payment
   reconciliation 98.84% of orders, the real-data figure V2 documented).
4. **Synthetic hub operating cost (R$705,000/month) exceeds the ledger's gross
   profit in 23 of 25 months.** It is a memo line and is never subtracted.
5. **No order-to-carrier mapping exists in Olist**, so the carrier mart compares
   each carrier's promise with the state's real delivery outcome. It is a what-if,
   not a carrier scorecard.
6. **Imported reorder points sit at about one unit**, so 96% of product-months sit
   at or below reorder. The `stock_status` column is the usable signal; the
   reorder comparison is reported but should not be read as an alert rate.
7. **The two synthetic cost models are not reconcilable** (V2 31.64% gross margin,
   ledger 40.57%). Both are shown with their scopes named; neither is averaged.
8. **Months of cover reaches 99** for products with no sales in a month; those
   rows are a divide-by-demand artefact, not a real 99-month stock position.
