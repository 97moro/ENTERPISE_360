"""Single source of truth for paths, windows and constants."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

DATA = ROOT / "data"
RAW = DATA / "raw"
EXTERNAL = DATA / "external"
SYNTHETIC = DATA / "synthetic"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"
DATA_DICTIONARY = DATA / "data_dictionary"

DOCS = ROOT / "docs"
DOCS_IMG = DOCS / "img"
REPORTS = ROOT / "reports"
MODELS_DIR = ROOT / "models"
DASHBOARDS = ROOT / "dashboards"
NOTEBOOKS = ROOT / "notebooks"

# PostgreSQL runs locally from the bundled server (see src/utils/db.py).
PGDATA = Path(os.environ.get("E360_PGDATA", PROCESSED / "pgdata"))
DB_NAME = os.environ.get("E360_DB", "enterprise360")

# The dataset is only complete inside this window; 2016 holds a handful of
# orders and the final two months of 2018 are truncated.
WINDOW_START = "2017-01-01"
WINDOW_END = "2018-09-01"      # exclusive

RAW_FILES = {
    "olist_orders_dataset.csv": "stg_orders",
    "olist_order_items_dataset.csv": "stg_order_items",
    "olist_order_payments_dataset.csv": "stg_order_payments",
    "olist_order_reviews_dataset.csv": "stg_order_reviews",
    "olist_customers_dataset.csv": "stg_customers",
    "olist_products_dataset.csv": "stg_products",
    "olist_sellers_dataset.csv": "stg_sellers",
    "olist_geolocation_dataset.csv": "stg_geolocation",
    "product_category_name_translation.csv": "stg_category_translation",
}

COMPANY = {
    "name": "Aurora Commerce Group",
    "tagline": "Global Business Intelligence, Data Engineering & Predictive Analytics Platform",
    "note": (
        "Aurora Commerce Group is a fictional company frame. The transaction data "
        "is the real public Olist Brazilian e-commerce dataset; cost, marketing and "
        "returns tables are clearly labelled synthetic extensions."
    ),
}

for folder in (RAW, EXTERNAL, SYNTHETIC, INTERIM, PROCESSED, DATA_DICTIONARY,
               DOCS_IMG, REPORTS, DASHBOARDS, NOTEBOOKS, MODELS_DIR):
    folder.mkdir(parents=True, exist_ok=True)
