# Architecture

## Design principles

1. **One source of truth per number.** Every figure in a dashboard, model or report is
   produced by SQL in this repository, not recalculated in Python or by hand.
2. **Grain stated up front.** `fact_orders` is one row per order; `fact_order_items` is
   one row per line. Aggregation happens before joins, never after.
3. **Fail loudly.** Staging keeps everything as TEXT; casting happens once, in the
   warehouse. Bad data breaks the build instead of silently changing a chart.
4. **Synthetic data is quarantined.** Its own tables, its own flag, its own docs.

## Layers

| Layer | Location | Responsibility |
|---|---|---|
| Ingestion | `src/ingestion/` | download raw CSVs, generate synthetic extensions |
| Staging | `database/staging/` | TEXT copies, one table per file |
| Warehouse | `database/warehouse/` | typed dimensions and facts, indexes, synthetic tables |
| Marts | `database/marts/` | business aggregates + ML feature marts |
| Views | `database/views/` | reusable 360-degree views for the app |
| SQL library | `sql/` | 40 documented business queries |
| ML | `src/machine_learning/`, `src/forecasting/` | six models, metrics, artefacts |
| Presentation | `dashboards/`, `application/` | static dashboard, Streamlit, FastAPI |
| Quality | `tests/` | grain, reconciliation, model sanity checks |

## Runtime

- **PostgreSQL** via the bundled `pgserver` package (no server install). Data dir:
  `data/processed/pgdata` (gitignored). The helper uses the host and dynamically
  selected port reported by `pgserver`; do not assume a fixed local port. It
  connects to the `postgres` maintenance database to check/create `E360_DB`
  (default `enterprise360`), then connects to that database. Set `E360_DSN` to
  use an external PostgreSQL server; `E360_DB` selects its project database.
- **Rebuild time** on a laptop: load 8.5s, marts 4.3s, SQL library 1.5s.
- **No cloud dependency**: the whole platform runs offline once the CSVs are downloaded.
- **Clean build inputs**: the nine licensed Olist CSVs are downloaded locally and
  excluded from Git; the V3 synthetic input CSV/CSV.GZ files and provenance are
  project assets required by the warehouse loader.

## Failure modes considered

| Risk | Mitigation |
|---|---|
| Payment rows duplicating order revenue | payments aggregated to order grain before the join |
| Geolocation fan-out (1M points per zip) | median point per zip prefix, primary key enforced |
| `customer_id` vs `customer_unique_id` confusion | dimension keyed on `customer_unique_id`, documented |
| Leakage in churn/CLV models | features restricted to what is known at the first order |
| Synthetic numbers read as real | `includes_synthetic_figures` flag + docs + UI warnings |
| Forecast over-confidence | naive baselines reported next to every model |
