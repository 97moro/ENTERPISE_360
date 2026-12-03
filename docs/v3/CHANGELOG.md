# V3 changelog (code level)

Everything here was run in this environment; the tests that cover it are in
`tests/test_v3.py`.

## Data and warehouse
- `database/staging/03_synthetic_project_a.sql` - staging tables for the four imported tables
- `database/warehouse/05_synthetic_project_a.sql` - warehouse tables plus `warehouse.synthetic_data_register`
- `src/transformation/load_postgres.py` - reads gzipped synthetic files, explicit `STAGING_SQL_COUNT`, 4 new tables in the check list
- `data/synthetic/` - four imported files (two gzipped), `PROVENANCE.md`

## Analytics
- `database/marts/05_v3_intelligence_marts.sql` - `mart_financial_pnl`, `mart_inventory_health`, `mart_carrier_performance`, `mart_data_quality`, `mart_metric_bridge`
- `sql/finance/07-08`, `sql/inventory/01-02`, `sql/logistics/07`, `sql/data_quality/01` - six new queries (34 -> 40)
- `src/transformation/build_marts.py` - builds the new mart file
- `src/visualization/export_powerbi.py` - exports the new marts and dimensions

## Application
- `application/frontend/app.py` - Inventory intelligence page; ledger P&L on Financial intelligence; V3 scorecard and synthetic register on Data quality; Data quality row counting fixed (libxml-free); footer updated

## Power BI
- `powerbi/build_pbip.py` - generates the PBIP from the exported CSVs
- `powerbi/ENTERPRISE_360_V3/` - 29 tables, 22 measures, 9 relationships, 8 pages, 44 visuals

## Tests and docs
- `tests/test_v3.py` - 15 tests (suite total is now 66)
- `tests/test_v2.py` - query count 34 -> 40
- `docs/v3/*` - the audit set, validation report and Power BI guide
- `Makefile` - `make pbip`
