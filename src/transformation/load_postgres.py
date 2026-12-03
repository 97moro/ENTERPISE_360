"""Build the ENTERPRISE 360 analytical database in PostgreSQL.

Steps
-----
1. start the bundled PostgreSQL server and create the database
2. create the schemas and the staging tables
3. COPY the nine raw CSVs into staging (all TEXT, faithful copy)
4. build the warehouse: dimensions, facts, indexes
5. report row counts and timings

Usage
-----
    python -m src.transformation.load_postgres
    python -m src.transformation.load_postgres --skip-warehouse
"""
from __future__ import annotations

import argparse
import gzip
import time
from pathlib import Path

from src.utils import db
from src.utils.config import DB_NAME, RAW, RAW_FILES, ROOT, SYNTHETIC

SYNTHETIC_FILES = {
    # Project B (V2) synthetic extensions
    "dim_product_cost.csv": "syn_product_cost",
    "fact_marketing_spend.csv": "syn_marketing_spend",
    "fact_returns.csv": "syn_returns",
    # Project A synthetic extensions imported in V3
    "fact_inventory_monthly.csv.gz": "syn_inventory",
    "fact_finance_ledger.csv.gz": "syn_finance_ledger",
    "dim_carrier_sla.csv": "syn_carrier_sla",
    "dim_warehouse.csv": "syn_warehouse",
}

SQL_FILES = [
    ("schemas", ROOT / "database" / "schema" / "01_schemas.sql"),
    ("staging", ROOT / "database" / "staging" / "01_staging_tables.sql"),
    ("stg-synth", ROOT / "database" / "staging" / "02_synthetic_tables.sql"),
    ("stg-synth-a", ROOT / "database" / "staging" / "03_synthetic_project_a.sql"),
    ("dimensions", ROOT / "database" / "warehouse" / "01_dimensions.sql"),
    ("facts", ROOT / "database" / "warehouse" / "02_facts.sql"),
    ("synth-wh", ROOT / "database" / "warehouse" / "04_synthetic_warehouse.sql"),
    ("synth-wh-a", ROOT / "database" / "warehouse" / "05_synthetic_project_a.sql"),
    ("indexes", ROOT / "database" / "warehouse" / "03_indexes.sql"),
]

# The first N entries of SQL_FILES create the staging schema and tables; the
# rest build the warehouse and must run after the COPY steps.
STAGING_SQL_COUNT = 4

CHECK_TABLES = [
    "staging.stg_orders", "staging.stg_order_items", "staging.stg_order_payments",
    "staging.stg_order_reviews", "staging.stg_customers", "staging.stg_products",
    "staging.stg_sellers", "staging.stg_geolocation", "staging.stg_category_translation",
    "warehouse.dim_date", "warehouse.dim_customer", "warehouse.dim_product",
    "warehouse.dim_seller", "warehouse.dim_geo", "warehouse.fact_orders",
    "warehouse.fact_order_items", "warehouse.fact_payments", "warehouse.fact_reviews",
    "warehouse.dim_product_cost", "warehouse.fact_marketing_spend", "warehouse.fact_returns",
    "warehouse.fact_inventory_monthly", "warehouse.fact_finance_ledger",
    "warehouse.dim_carrier_sla", "warehouse.dim_warehouse",
]


def copy_csv(conn, table: str, path: Path) -> int:
    # The two largest synthetic files ship gzipped to keep the deliverable
    # small; COPY reads them straight from the compressed stream.
    opener = gzip.open if path.suffix == ".gz" else open
    with conn.cursor() as cur, opener(path, "rt", encoding="utf-8") as handle:
        cur.copy_expert(
            f"COPY {table} FROM STDIN WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')",
            handle,
        )
    conn.commit()
    with conn.cursor() as cur:
        cur.execute(f"SELECT count(*) FROM {table}")
        return cur.fetchone()[0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-warehouse", action="store_true")
    args = ap.parse_args()

    t0 = time.time()
    db.ensure_database(DB_NAME)
    print(f"database {DB_NAME} ready")

    with db.connect(DB_NAME) as conn:
        for label, path in SQL_FILES[:STAGING_SQL_COUNT]:
            started = time.time()
            db.run_sql_file(conn, path)
            print(f"  {label:<12} {time.time() - started:6.2f}s  ({path.name})")

        for filename, table in RAW_FILES.items():
            path = RAW / filename
            if not path.exists():
                raise SystemExit(f"missing {path} - run: python -m src.ingestion.download_data")
            started = time.time()
            rows = copy_csv(conn, f"staging.{table}", path)
            print(f"  load {table:<26} {rows:>9,} rows  {time.time() - started:6.2f}s")

        for filename, table in SYNTHETIC_FILES.items():
            path = SYNTHETIC / filename
            if not path.exists():
                raise SystemExit(f"missing {path} - run: python -m src.ingestion.generate_synthetic")
            started = time.time()
            rows = copy_csv(conn, f"staging.{table}", path)
            print(f"  load {table:<26} {rows:>9,} rows  {time.time() - started:6.2f}s  [SYNTHETIC]")

        if not args.skip_warehouse:
            for label, path in SQL_FILES[STAGING_SQL_COUNT:]:
                started = time.time()
                db.run_sql_file(conn, path)
                print(f"  {label:<12} {time.time() - started:6.2f}s  ({path.name})")

        print("\nrow counts")
        with conn.cursor() as cur:
            for table in CHECK_TABLES:
                cur.execute(f"SELECT count(*) FROM {table}")
                print(f"  {table:<34} {cur.fetchone()[0]:>9,}")

    print(f"\ndone in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
