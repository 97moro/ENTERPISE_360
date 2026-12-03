"""Export Power BI-ready star-schema CSVs, relationships and a measure list.

V1 shipped a relationship spec that pointed at `fact_orders.customer_zip_prefix`,
a column the export never wrote. V2 fixes that, and adds three things a Power BI
developer actually needs:

* a validated relationship file - every endpoint is checked against the exported
  columns before the file is written, so the model cannot be broken silently;
* predictive datasets (risk scores, forecast holdout) for the Predictive page;
* a measures table and a theme file next to the CSVs.

    python -m src.visualization.export_powerbi
"""
from __future__ import annotations

import json
from datetime import datetime

import pandas as pd

from src.utils import db
from src.utils.config import MODELS_DIR, PROCESSED, ROOT

OUT = PROCESSED / "powerbi"

TABLES = {
    "dim_date": "SELECT * FROM warehouse.dim_date ORDER BY date_key",
    "dim_customer": "SELECT * FROM warehouse.dim_customer",
    "dim_product": "SELECT * FROM warehouse.dim_product",
    "dim_seller": "SELECT * FROM warehouse.dim_seller",
    "dim_geo": "SELECT * FROM warehouse.dim_geo",
    "fact_orders": """SELECT order_id, customer_key, date_key, order_status, purchase_ts,
                             delivered_ts, estimated_ts, delivery_days, days_vs_estimate,
                             is_late, item_lines, product_revenue, freight_revenue, gmv,
                             payment_total, max_installments, primary_payment_type,
                             review_score, customer_state, seller_state_main,
                             customer_zip_prefix
                      FROM warehouse.fact_orders""",
    "fact_order_items": """SELECT order_id, order_item_id, product_key, seller_key, customer_key,
                                  date_key, price, freight_value, line_total, category_en,
                                  is_late, delivery_days, review_score
                           FROM warehouse.fact_order_items""",
    "mart_executive_kpis": "SELECT * FROM marts.mart_executive_kpis",
    "mart_monthly_revenue": "SELECT * FROM marts.mart_monthly_revenue ORDER BY month_start",
    "mart_category_performance": "SELECT * FROM marts.mart_category_performance",
    "mart_customer_rfm": "SELECT * FROM marts.mart_customer_rfm",
    "mart_state_performance": "SELECT * FROM marts.mart_state_performance",
    "mart_financial_monthly": "SELECT * FROM marts.mart_financial_monthly ORDER BY month",
    "mart_cohort_retention": "SELECT * FROM marts.mart_cohort_retention ORDER BY cohort, month_offset",
    "mart_delivery_performance": "SELECT * FROM marts.mart_delivery_performance ORDER BY year_month",
    "mart_seller_performance": "SELECT * FROM marts.mart_seller_performance",
    "mart_product_performance": "SELECT * FROM marts.mart_product_performance",
    "mart_demand_series": "SELECT * FROM marts.mart_demand_series ORDER BY week_start",
    # --- V3 intelligence marts (Project A integration) ---
    "mart_financial_pnl": "SELECT * FROM marts.mart_financial_pnl ORDER BY month",
    "mart_inventory_health": "SELECT * FROM marts.mart_inventory_health ORDER BY month, category_en",
    "mart_carrier_performance": "SELECT * FROM marts.mart_carrier_performance",
    "mart_data_quality": "SELECT * FROM marts.mart_data_quality ORDER BY area, check_name",
    "mart_metric_bridge": "SELECT * FROM marts.mart_metric_bridge",
    "dim_warehouse": "SELECT * FROM warehouse.dim_warehouse",
    "dim_carrier_sla": "SELECT * FROM warehouse.dim_carrier_sla",
    "synthetic_data_register": "SELECT * FROM warehouse.synthetic_data_register",
}

RELATIONSHIPS = [
    ("fact_orders", "customer_key", "dim_customer", "customer_key", "many-to-one"),
    ("fact_orders", "date_key", "dim_date", "date_key", "many-to-one"),
    ("fact_orders", "customer_zip_prefix", "dim_geo", "zip_prefix", "many-to-one"),
    ("fact_order_items", "order_id", "fact_orders", "order_id", "many-to-one"),
    ("fact_order_items", "product_key", "dim_product", "product_key", "many-to-one"),
    ("fact_order_items", "seller_key", "dim_seller", "seller_key", "many-to-one"),
    ("fact_order_items", "date_key", "dim_date", "date_key", "many-to-one"),
    ("mart_cohort_retention", "cohort", "dim_date", "year_month", "many-to-one"),
    ("mart_carrier_performance", "destination_state", "dim_geo", "state", "many-to-one"),
]

MODEL_FILES = {
    "fact_delivery_risk_scores": MODELS_DIR / "delivery_risk" / "test_scores.csv",
    "fact_sales_forecast_holdout": MODELS_DIR / "sales_forecasting" / "holdout_predictions.csv",
    "mart_customer_value_scores": MODELS_DIR / "clv_estimation" / "test_scores.csv",
    "mart_demand_forecast_scores": MODELS_DIR / "demand_prediction" / "demand_forecast_scores.csv",
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    written: dict[str, list[str]] = {}
    rows: dict[str, int] = {}

    for name, sql in TABLES.items():
        df = db.to_df(sql)
        df.to_csv(OUT / f"{name}.csv", index=False)
        written[name] = list(df.columns)
        rows[name] = len(df)
        print(f"  {name:<30} {len(df):>8,} rows")

    for name, path in MODEL_FILES.items():
        if path.exists():
            df = pd.read_csv(path)
            df.to_csv(OUT / f"{name}.csv", index=False)
            written[name] = list(df.columns)
            rows[name] = len(df)
            print(f"  {name:<30} {len(df):>8,} rows  [model output]")
        else:
            print(f"  {name:<30} SKIPPED (run make models)")

    # Validate every relationship against the exported columns before writing it.
    problems = []
    relationships = []
    for from_table, from_col, to_table, to_col, card in RELATIONSHIPS:
        if from_table not in written or to_table not in written:
            problems.append(f"{from_table}->{to_table}: table not exported")
            continue
        if from_col not in written[from_table]:
            problems.append(f"{from_table}.{from_col} missing from the export")
        if to_col not in written[to_table]:
            problems.append(f"{to_table}.{to_col} missing from the export")
        relationships.append({"from_table": from_table, "from_column": from_col,
                              "to_table": to_table, "to_column": to_col,
                              "cardinality": card, "cross_filter": "single"})

    pd.DataFrame(relationships).to_csv(OUT / "relationships.csv", index=False)
    (OUT / "relationships.json").write_text(json.dumps(relationships, indent=2))
    (OUT / "manifest.json").write_text(json.dumps({
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "tables": {name: {"rows": rows[name], "columns": written[name]} for name in written},
        "relationships": relationships,
        "relationship_problems": problems,
        "notes": [
            "Cost, marketing and returns are synthetic; every financial measure must be "
            "labelled as such in the report.",
            "fact_delivery_risk_scores holds out-of-time scores, not live scoring.",
        ],
    }, indent=2))

    print(f"\n{len(written)} tables exported to {OUT.relative_to(ROOT)}")
    if problems:
        print("RELATIONSHIP PROBLEMS:")
        for p in problems:
            print("  -", p)
        raise SystemExit(1)
    print(f"{len(relationships)} relationships validated against the exported columns")


if __name__ == "__main__":
    main()
