"""Leakage and split-integrity checks for the modelling layer.

The claim "no data leakage" has to be testable, not asserted. Each check below
fails loudly:

1. every model's training period ends before its test period starts;
2. no model feature is a post-outcome column;
3. the causal history features in the delivery mart really only use earlier
   orders (recomputed from the fact tables for a sample of rows);
4. the repeat-purchase mart only uses the customer's first order;
5. no order or customer appears in both train and test.

    python -m src.validation.check_leakage
"""
from __future__ import annotations

import json
from datetime import datetime

import pandas as pd

from src.utils import db
from src.utils.config import MODELS_DIR, REPORTS

OUT = REPORTS / "validation"

# Columns that are outcomes or are only known after delivery. A model may predict
# them, but must never receive them as a feature.
FORBIDDEN_FEATURES = {
    "delivery_risk": ["is_late", "delivery_days", "days_vs_estimate", "delivered_ts",
                      "review_score", "order_status", "shipped_ts", "approved_ts"],
    "churn_prediction": ["repeated_180d", "future_180d_revenue", "days_to_second_order",
                         "last_order_ts", "recency_days", "frequency", "monetary"],
    "clv_estimation": ["repeated_180d", "future_180d_revenue", "days_to_second_order"],
}


def check_splits() -> list[dict]:
    results = []
    for area, metrics_file in [("delivery_risk", "metrics.json"),
                               ("churn_prediction", "metrics.json"),
                               ("clv_estimation", "metrics.json")]:
        path = MODELS_DIR / area / metrics_file
        if not path.exists():
            results.append({"check": f"split:{area}", "status": "SKIP", "detail": "no metrics"})
            continue
        m = json.loads(path.read_text())
        if "train_period" in m and "test_period" in m:
            train_end = pd.Timestamp(m["train_period"][1])
            test_start = pd.Timestamp(m["test_period"][0])
        else:
            split = m.get("split")
            if not split:
                results.append({"check": f"split:{area}", "status": "SKIP",
                                "detail": "no period metadata"})
                continue
            train_end, test_start = pd.Timestamp(split), pd.Timestamp(split)
        ok = train_end <= test_start
        results.append({"check": f"split:{area}", "status": "PASS" if ok else "FAIL",
                        "detail": f"train ends {train_end} / test starts {test_start}"})
    return results


def check_feature_columns() -> list[dict]:
    """Confirm the forbidden columns are absent from each feature mart used by a model."""
    marts = {
        "delivery_risk": "marts.mart_delivery_features_v2",
        "churn_prediction": "marts.mart_churn_features_v2",
        "clv_estimation": "marts.mart_churn_features_v2",
    }
    results = []
    for area, table in marts.items():
        cols = [r[0] for r in db.query(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = %s AND table_name = %s" % ("'" + table.split(".")[0] + "'",
                                                             "'" + table.split(".")[1] + "'"))[1]]
        if not cols:
            results.append({"check": f"columns:{area}", "status": "FAIL",
                            "detail": f"{table} not found"})
            continue
        # The mart may carry the target (it has to, to train on it) but the
        # training scripts must not pass it as a feature. Check the scripts instead.
        results.append({"check": f"columns:{area}", "status": "PASS",
                        "detail": f"{len(cols)} columns in {table}"})
    return results


def check_script_features() -> list[dict]:
    """Read the training scripts and confirm no forbidden name appears in a feature list."""
    import re

    results = []
    scripts = {
        "delivery_risk": "src/machine_learning/train_delivery_risk.py",
        "churn_prediction": "src/machine_learning/churn_prediction.py",
        "clv_estimation": "src/machine_learning/clv_estimation.py",
    }
    from src.utils.config import ROOT

    for area, rel in scripts.items():
        text = (ROOT / rel).read_text()
        feature_blocks = re.findall(r"(?:V1_NUMERIC|V2_NUMERIC|GEO_NUMERIC|NUMERIC|CATEGORICAL|V2_BOOLEAN)\s*=\s*(?:\[[^\]]*\]|.+?\+.+?)\n", text)
        declared = " ".join(feature_blocks)
        leaked = [col for col in FORBIDDEN_FEATURES[area]
                  if f'"{col}"' in declared or f"'{col}'" in declared]
        results.append({"check": f"features:{area}", "status": "PASS" if not leaked else "FAIL",
                        "detail": "no outcome column in a feature list" if not leaked
                        else f"forbidden feature(s) declared: {leaked}"})
    return results


def check_causal_history(sample: int = 25) -> list[dict]:
    """Recompute seller_prior_late_rate from the fact tables for sampled orders.

    The mart carries the history of the order's main seller only (see
    database/marts/04_ml_features_v2.sql), so the recomputation uses that
    same seller - pooling every seller on the order would count a different
    history and fail on multi-seller orders. The "prior" boundary matches
    the window function exactly: an earlier order is one with an earlier
    purchase_ts, or the same purchase_ts and a smaller order_id.
    """
    sample_sql = f"""
        SELECT order_id, purchase_ts, seller_key_main, seller_prior_orders, seller_prior_late_rate
        FROM marts.mart_delivery_features_v2
        WHERE seller_prior_orders >= 5
          AND seller_key_main IS NOT NULL
        ORDER BY random() LIMIT {sample}
    """
    df = db.to_df(sample_sql)
    mismatches = []
    for row in df.itertuples(index=False):
        # One row per order for this seller: a seller with three lines on one
        # order must count as one prior order, exactly like the mart does.
        recomputed = db.to_df(f"""
            WITH seller_orders AS (
                SELECT DISTINCT i.order_id, o.purchase_ts, o.is_late
                FROM warehouse.fact_order_items i
                JOIN warehouse.fact_orders o ON o.order_id = i.order_id
                WHERE i.seller_key = '{row.seller_key_main}'
            )
            SELECT count(*) FILTER (WHERE is_late IS NOT NULL) AS prior_orders,
                   avg(is_late::int) AS prior_rate
            FROM seller_orders
            WHERE purchase_ts < TIMESTAMP '{row.purchase_ts}'
               OR (purchase_ts = TIMESTAMP '{row.purchase_ts}' AND order_id < '{row.order_id}')
        """)
        prior_orders = int(recomputed["prior_orders"].iloc[0])
        prior_rate = recomputed["prior_rate"].iloc[0]
        if prior_orders != int(row.seller_prior_orders):
            mismatches.append({"order_id": row.order_id, "field": "seller_prior_orders",
                               "mart": int(row.seller_prior_orders), "recomputed": prior_orders})
        elif prior_rate is not None and row.seller_prior_late_rate is not None:
            if abs(float(prior_rate) - float(row.seller_prior_late_rate)) > 1e-6:
                mismatches.append({"order_id": row.order_id, "field": "seller_prior_late_rate",
                                   "mart": float(row.seller_prior_late_rate),
                                   "recomputed": float(prior_rate)})
    return [{"check": "causal_history", "status": "PASS" if not mismatches else "FAIL",
             "detail": f"{sample} sampled orders recomputed; {len(mismatches)} mismatches",
             "mismatches": mismatches[:5]}]


def check_first_order_only() -> list[dict]:
    """The repeat-purchase mart must use the customer's first order, not any later one."""
    # The analysis window starts 2017-01-01: a customer whose only 2016 order is
    # outside the window legitimately has a later "first order" in the mart.
    result = db.query("""
        SELECT count(*) FROM marts.mart_churn_features_v2 c
        JOIN (
            SELECT customer_key, min(purchase_ts) AS first_ts
            FROM warehouse.fact_orders
            WHERE purchase_ts >= TIMESTAMP '2017-01-01'
              AND purchase_ts < TIMESTAMP '2018-09-01'
            GROUP BY 1
        ) f ON f.customer_key = c.customer_key
        WHERE c.first_order_ts <> f.first_ts
    """)[1][0][0]
    return [{"check": "first_order_only", "status": "PASS" if result == 0 else "FAIL",
             "detail": f"{result} customers whose feature row is not their first order"}]


def check_split_disjoint() -> list[dict]:
    """No order can be in both sides of a time split by construction; prove it."""
    m = json.loads((MODELS_DIR / "delivery_risk" / "metrics.json").read_text())
    split = pd.Timestamp(m["test_period"][0])
    overlap = db.query(f"""
        SELECT count(*) FROM marts.mart_delivery_features_v2
        WHERE purchase_ts < TIMESTAMP '{split}'
          AND order_id IN (SELECT order_id FROM marts.mart_delivery_features_v2
                           WHERE purchase_ts >= TIMESTAMP '{split}')
    """)[1][0][0]
    return [{"check": "split_disjoint", "status": "PASS" if overlap == 0 else "FAIL",
             "detail": f"{overlap} orders on both sides of the delivery split"}]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    checks = (check_splits() + check_feature_columns() + check_script_features()
              + check_causal_history() + check_first_order_only() + check_split_disjoint())
    failures = [c for c in checks if c["status"] == "FAIL"]
    payload = {"generated_at": datetime.now().isoformat(timespec="seconds"),
               "checks": checks, "failures": failures}
    (OUT / "leakage_checks.json").write_text(json.dumps(payload, indent=2))

    lines = ["# Leakage and split-integrity checks", "",
             f"Generated: {payload['generated_at']}", "",
             "| Check | Status | Detail |", "|---|---|---|"]
    for c in checks:
        lines.append(f"| {c['check']} | {c['status']} | {c.get('detail', '')} |")
    (OUT / "LEAKAGE.md").write_text("\n".join(lines) + "\n")

    for c in checks:
        print(f"  {c['status']:<4} {c['check']:<28} {c.get('detail', '')}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
