"""Independent reconciliation of the warehouse against the raw CSVs.

Why this exists
---------------
Every number in this project comes out of PostgreSQL. If a load or a join is
wrong, the SQL library, the dashboard and the notebooks all agree with each
other and all agree with the mistake. This script recomputes the headline
metrics straight from the raw CSV files with pandas - a completely separate
path - and compares them with the warehouse. Any drift above tolerance fails.

    python -m src.validation.reconcile_metrics
"""
from __future__ import annotations

import json
from datetime import datetime

import numpy as np
import pandas as pd

from src.utils import db
from src.utils.config import PROCESSED, RAW, REPORTS

OUT = REPORTS / "validation"
WINDOW_START = pd.Timestamp("2017-01-01")
WINDOW_END = pd.Timestamp("2018-09-01")

# (name, tolerance) - tolerance is an absolute difference in the metric's own unit
CHECKS: list[tuple[str, float]] = [
    ("orders_in_window", 0),
    ("product_revenue", 1.0),
    ("freight_revenue", 1.0),
    ("gmv", 1.0),
    ("item_lines", 0),
    ("customers", 0),
    ("avg_review_score", 0.01),
    ("late_rate_pct", 0.05),
    ("repeat_customer_rate_pct", 0.05),
]


def raw_frames() -> dict[str, pd.DataFrame]:
    orders = pd.read_csv(RAW / "olist_orders_dataset.csv", dtype=str)
    items = pd.read_csv(RAW / "olist_order_items_dataset.csv", dtype=str)
    reviews = pd.read_csv(RAW / "olist_order_reviews_dataset.csv", dtype=str)
    customers = pd.read_csv(RAW / "olist_customers_dataset.csv", dtype=str)
    products = pd.read_csv(RAW / "olist_products_dataset.csv", dtype=str)
    translation = pd.read_csv(RAW / "product_category_name_translation.csv", dtype=str)
    payments = pd.read_csv(RAW / "olist_order_payments_dataset.csv", dtype=str)
    return {"orders": orders, "items": items, "reviews": reviews,
            "customers": customers, "products": products,
            "translation": translation, "payments": payments}


def compute_raw(frames: dict[str, pd.DataFrame]) -> dict:
    orders = frames["orders"].copy()
    orders["purchase_ts"] = pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce")
    orders["delivered_ts"] = pd.to_datetime(orders["order_delivered_customer_date"], errors="coerce")
    orders["estimated_ts"] = pd.to_datetime(orders["order_estimated_delivery_date"], errors="coerce")
    orders = orders[(orders["purchase_ts"] >= WINDOW_START) & (orders["purchase_ts"] < WINDOW_END)]
    order_ids = set(orders["order_id"])

    items = frames["items"]
    items = items[items["order_id"].isin(order_ids)].copy()
    items["price"] = pd.to_numeric(items["price"], errors="coerce")
    items["freight_value"] = pd.to_numeric(items["freight_value"], errors="coerce")

    reviews = frames["reviews"]
    reviews = reviews[reviews["order_id"].isin(order_ids)].copy()
    reviews["review_score"] = pd.to_numeric(reviews["review_score"], errors="coerce")
    # One review per order: latest by creation date, which is what the warehouse keeps.
    reviews["review_creation_date"] = pd.to_datetime(reviews["review_creation_date"], errors="coerce")
    latest = (reviews.sort_values("review_creation_date")
                     .groupby("order_id", as_index=False).last())

    customers = frames["customers"]
    person = orders.merge(customers[["customer_id", "customer_unique_id", "customer_state"]], on="customer_id", how="left")

    delivered = orders[orders["delivered_ts"].notna() & orders["estimated_ts"].notna()]
    late = delivered[delivered["delivered_ts"] > delivered["estimated_ts"]]

    repeat = person.groupby("customer_unique_id")["order_id"].count()

    by_category = (items.merge(frames["products"][["product_id", "product_category_name"]],
                               on="product_id", how="left")
                        .merge(frames["translation"], on="product_category_name", how="left"))
    by_category["category_en"] = by_category["product_category_name_english"].fillna("unknown")
    category_revenue = (by_category.groupby("category_en")["price"].sum()
                        .sort_values(ascending=False).head(5).round(2).to_dict())

    state_revenue = (person.merge(items.groupby("order_id")["price"].sum().rename("rev"),
                                  left_on="order_id", right_index=True, how="left")
                           .groupby("customer_state")["rev"].sum()
                           .sort_values(ascending=False).head(5).round(2).to_dict())

    monthly = (person.assign(ym=person["purchase_ts"].dt.strftime("%Y-%m"))
                     .merge(items.groupby("order_id")["price"].sum().rename("rev"),
                            left_on="order_id", right_index=True, how="left")
                     .groupby("ym")["rev"].sum().round(2))

    return {
        "orders_in_window": int(len(orders)),
        "product_revenue": round(float(items["price"].sum()), 2),
        "freight_revenue": round(float(items["freight_value"].sum()), 2),
        "gmv": round(float(items["price"].sum() + items["freight_value"].sum()), 2),
        "item_lines": int(len(items)),
        "customers": int(person["customer_unique_id"].nunique()),
        "avg_review_score": round(float(latest["review_score"].mean()), 4),
        "late_rate_pct": round(100 * len(late) / len(delivered), 4),
        "repeat_customer_rate_pct": round(100 * (repeat > 1).sum() / repeat.shape[0], 4),
        "top5_categories": category_revenue,
        "top5_states": state_revenue,
        "monthly_revenue_sample": {k: float(monthly.get(k, np.nan))
                                   for k in ("2017-01", "2017-11", "2018-08")},
        "payment_rows": int(len(frames["payments"])),
    }


def compute_warehouse() -> dict:
    kpis = db.to_df("SELECT * FROM marts.mart_executive_kpis").iloc[0]
    categories = db.to_df("SELECT category_en, revenue FROM marts.mart_category_performance "
                          "ORDER BY revenue DESC LIMIT 5")
    states = db.to_df("SELECT state, revenue FROM marts.mart_state_performance "
                      "ORDER BY revenue DESC LIMIT 5")
    monthly = db.to_df("SELECT year_month, revenue FROM marts.mart_monthly_revenue")
    monthly = dict(zip(monthly["year_month"], monthly["revenue"]))
    payments = db.query("SELECT count(*) FROM warehouse.fact_payments")[1][0][0]
    return {
        "orders_in_window": int(kpis["orders"]),
        "product_revenue": round(float(kpis["product_revenue"]), 2),
        "freight_revenue": round(float(kpis["gmv"] - kpis["product_revenue"]), 2),
        "gmv": round(float(kpis["gmv"]), 2),
        "item_lines": int(kpis["items_sold"]),
        "customers": int(kpis["customers"]),
        "avg_review_score": round(float(kpis["avg_review_score"]), 4),
        "late_rate_pct": round(float(kpis["late_delivery_rate_pct"]), 4),
        "repeat_customer_rate_pct": round(float(kpis["repeat_customer_rate_pct"]), 4),
        "top5_categories": dict(zip(categories["category_en"], categories["revenue"])),
        "top5_states": dict(zip(states["state"], states["revenue"])),
        "monthly_revenue_sample": {k: float(monthly.get(k, np.nan))
                                   for k in ("2017-01", "2017-11", "2018-08")},
        "payment_rows": int(payments),
    }


def compare(raw: dict, warehouse: dict) -> list[dict]:
    rows = []
    for name, tol in CHECKS:
        r, w = raw[name], warehouse[name]
        diff = float(abs(r - w))
        rows.append({"metric": name, "raw_csv": r, "warehouse": w,
                     "abs_diff": round(diff, 4), "tolerance": tol,
                     "status": "PASS" if diff <= tol else "FAIL"})
    for key in ("top5_categories", "top5_states", "monthly_revenue_sample"):
        for label, raw_value in raw[key].items():
            wh_value = warehouse[key].get(label)
            diff = abs(float(raw_value) - float(wh_value)) if wh_value is not None else float("inf")
            rows.append({"metric": f"{key}[{label}]", "raw_csv": round(float(raw_value), 2),
                         "warehouse": round(float(wh_value), 2) if wh_value is not None else None,
                         "abs_diff": round(diff, 2), "tolerance": 1.0,
                         "status": "PASS" if diff <= 1.0 else "FAIL"})
    return rows


def markdown(rows: list[dict], raw: dict, warehouse: dict) -> str:
    failures = [r for r in rows if r["status"] == "FAIL"]
    lines = [
        "# Reconciliation report - warehouse vs raw CSV",
        "",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "",
        "Every headline metric is recomputed from the raw CSV files with pandas and compared",
        "with the PostgreSQL warehouse. This is an independent path: it shares no SQL with",
        "the transformation layer.",
        "",
        f"Checks: **{len(rows)}**, failures: **{len(failures)}**",
        "",
        "| Metric | Raw CSV | Warehouse | Diff | Tolerance | Status |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(f"| {row['metric']} | {row['raw_csv']:,} | {row['warehouse']:,} | "
                     f"{row['abs_diff']:,} | {row['tolerance']} | {row['status']} |")
    lines += [
        "",
        "## Notes",
        "",
        "* Revenue is item price only; GMV adds freight. Both are real Olist figures.",
        "* Late = delivered timestamp later than the promised date, on delivered orders.",
        "* Review = latest review per order, matching `warehouse.fact_orders`.",
        "* Repeat = a `customer_unique_id` with more than one order in the window.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    frames = raw_frames()
    raw = compute_raw(frames)
    warehouse = compute_warehouse()
    rows = compare(raw, warehouse)
    failures = [r for r in rows if r["status"] == "FAIL"]

    (OUT / "reconciliation.json").write_text(json.dumps(
        {"generated_at": datetime.now().isoformat(timespec="seconds"),
         "checks": rows, "failures": failures}, indent=2))
    (OUT / "RECONCILIATION.md").write_text(markdown(rows, raw, warehouse))
    (OUT / "reconciliation.csv").write_text(pd.DataFrame(rows).to_csv(index=False))

    print(f"{len(rows)} checks, {len(failures)} failures")
    for row in failures:
        print(f"  FAIL {row['metric']}: raw={row['raw_csv']} warehouse={row['warehouse']}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
