# Synthetic data provenance

Seven synthetic tables exist in the warehouse. Six come from two different
generators, and every one of them is registered in
`warehouse.synthetic_data_register` with its grain, origin, seed and row count.

| File | Rows | Origin | Seed | Grain |
|---|---|---|---|---|
| `dim_product_cost.csv` | 32,951 | V2 generator (`src/ingestion/generate_synthetic.py`) | 360360 | product |
| `fact_marketing_spend.csv` | 100 | V2 generator | 360360 | month x channel |
| `fact_returns.csv` | 2,970 | V2 generator | 360360 | returned order line |
| `fact_inventory_monthly.csv.gz` | 374,782 | Project A generator (imported) | 42 | product x seller x month |
| `fact_finance_ledger.csv.gz` | 483,015 | Project A generator (imported) | 42 | order x ledger entry |
| `dim_carrier_sla.csv` | 216 | Project A generator (imported) | 42 | carrier x service level x state |
| `dim_warehouse.csv` | 6 | Project A generator (imported) | 42 | distribution hub |

## What was imported and what was not regenerated

The four Project A tables are shipped as the exact files Project A produced and
were imported, not regenerated: their generator depends on Project A's SQLite
schema and was not ported. Importing them was verified, not assumed - every row
joins to a real key (374,782/374,782 inventory rows to `dim_product`;
483,015/483,015 ledger rows to `fact_orders`).

Two of them ship gzipped (`*.csv.gz`) to keep the deliverable small; the loader
reads them straight from the compressed stream.

## Rules these tables follow

1. No synthetic row is ever inserted into a real fact table.
2. Every mart that touches one carries `includes_synthetic_figures = true`.
3. The ledger's revenue entries equal the real delivered order value
   (R$13,221,498.11), so only the cost lines are invented; that is stated on
   every page that shows the P&L.
4. Where two synthetic cost models disagree (V2's cost model 31.64% gross margin
   vs the ledger 40.57%), both are reported with their scopes named and neither
   is averaged into a single "margin".
