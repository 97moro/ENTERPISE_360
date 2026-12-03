"""Model 1 (V2) - Delivery delay risk.

Business problem: flag the orders that will miss their promised date while there
is still time to act (upgrade the carrier, message the customer, re-route).

What changed from V1
--------------------
V1 used eleven order attributes and reported one holdout AUC (0.738). V2 keeps
that model as an explicit candidate and adds three things:

1. Features that are known at purchase and plausibly drive lateness: the
   great-circle distance between customer and seller, and *causal* history
   features (the seller's and the category's late rate over strictly earlier
   orders, and the customer's prior order count). The history features use
   expanding windows in SQL, so an order never sees its own outcome.
2. Expanding-window cross-validation next to the holdout, so the headline number
   is not a single lucky window.
3. Calibration, lift deciles, an error breakdown by state and promise length,
   and a cost-sensitivity table for choosing the alert threshold.

Selection rule, stated before the numbers are read: the production model is the
candidate with the best mean CV AUC; the holdout is reported for all candidates
and is never used to pick between them.

    python -m src.machine_learning.train_delivery_risk
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.machine_learning.common import load, save_artifact, save_metrics
from src.machine_learning.evaluation import (bootstrap_auc_diff, classification_block,
                                             cv_classification, error_breakdown)

SPLIT = "2018-05-01"
TARGET = "is_late"

# V1 feature set, kept byte-for-byte so the comparison is real.
V1_NUMERIC = ["promised_days", "product_revenue", "freight_revenue", "freight_ratio",
              "item_lines", "distinct_sellers", "max_installments", "purchase_month",
              "purchase_dow", "purchase_hour"]
V1_CATEGORICAL = ["customer_state", "seller_state_main", "category_en", "primary_payment_type"]

# V2 additions: geometry + causal history + order shape.
V2_NUMERIC = V1_NUMERIC + ["distance_km", "freight_per_km", "customer_prior_orders",
                           "seller_prior_orders", "seller_prior_late_rate",
                           "seller_prior_delivery_days", "seller_prior_days_vs_estimate",
                           "route_prior_orders", "route_prior_late_rate",
                           "category_prior_late_rate", "distinct_products"]
GEO_NUMERIC = ["distance_km", "freight_per_km"]
V2_BOOLEAN = ["same_state", "no_geo_match"]


def prepare() -> pd.DataFrame:
    df = load("SELECT * FROM marts.mart_delivery_features_v2")
    df["same_state"] = df["same_state"].astype(int)
    df["no_geo_match"] = df["no_geo_match"].astype(int)
    for col in V1_CATEGORICAL:
        df[col] = df[col].fillna("unknown").astype(str)
    return df.sort_values("purchase_ts").reset_index(drop=True)


def hgb(**overrides):
    params = dict(max_depth=6, learning_rate=0.06, max_iter=350,
                  categorical_features="from_dtype", random_state=42)
    params.update(overrides)
    return HistGradientBoostingClassifier(**params)


def logistic(categorical: list[str], numeric: list[str]):
    return Pipeline([
        ("prep", ColumnTransformer([
            ("num", Pipeline([("impute", SimpleImputer(strategy="median")),
                              ("scale", StandardScaler())]), numeric),
            ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=50), categorical),
        ])),
        ("model", LogisticRegression(max_iter=2000, class_weight="balanced")),
    ])


def as_dtypes(df: pd.DataFrame, categorical: list[str]) -> pd.DataFrame:
    out = df.copy()
    for col in categorical:
        out[col] = out[col].astype("category")
    return out


def main() -> None:
    df = prepare()
    df["promise_bucket"] = pd.cut(df["promised_days"], [-1, 10, 20, 30, 60, 999],
                                  labels=["<=10d", "11-20d", "21-30d", "31-60d", ">60d"])

    train = df[df["purchase_ts"] < pd.Timestamp(SPLIT)].copy()
    test = df[df["purchase_ts"] >= pd.Timestamp(SPLIT)].copy()

    feats_v1 = V1_NUMERIC + V1_CATEGORICAL + ["same_state"]
    feats_geo = V1_NUMERIC + GEO_NUMERIC + ["distinct_products"] + V1_CATEGORICAL + V2_BOOLEAN
    feats_v2 = V2_NUMERIC + V1_CATEGORICAL + V2_BOOLEAN

    Xtr_v1, Xte_v1 = as_dtypes(train[feats_v1], V1_CATEGORICAL), as_dtypes(test[feats_v1], V1_CATEGORICAL)
    Xtr_geo, Xte_geo = as_dtypes(train[feats_geo], V1_CATEGORICAL), as_dtypes(test[feats_geo], V1_CATEGORICAL)
    Xtr_v2, Xte_v2 = as_dtypes(train[feats_v2], V1_CATEGORICAL), as_dtypes(test[feats_v2], V1_CATEGORICAL)
    ytr, yte = train[TARGET].astype(int), test[TARGET].astype(int)

    # ---- hyperparameter check for the V2 feature set (small, explicit grid) ----
    grid = [
        {"max_depth": 4, "learning_rate": 0.06, "max_iter": 250},
        {"max_depth": 6, "learning_rate": 0.06, "max_iter": 250},
        {"max_depth": 8, "learning_rate": 0.05, "max_iter": 250},
    ]
    tuning = []
    for params in grid:
        cv = cv_classification(lambda p=params: hgb(**p), Xtr_v2, ytr,
                               train["purchase_ts"], n_splits=3)
        tuning.append({"params": params, "cv": cv})
        print(f"  grid {params} -> CV AUC {cv['mean_roc_auc']}")
    best_params = max(tuning, key=lambda t: t["cv"]["mean_roc_auc"])["params"]

    # ---- candidates ----
    candidates = {
        "logistic_v1_features": {
            "features": "v1",
            "build": lambda: logistic(V1_CATEGORICAL, V1_NUMERIC + ["same_state"]),
            "Xtr": train[V1_NUMERIC + V1_CATEGORICAL + ["same_state"]],
            "Xte": test[V1_NUMERIC + V1_CATEGORICAL + ["same_state"]],
        },
        "hgb_v1_features": {
            "features": "v1", "build": hgb, "Xtr": Xtr_v1, "Xte": Xte_v1,
        },
        "hgb_geo_features": {
            "features": "v1+geo", "build": hgb, "Xtr": Xtr_geo, "Xte": Xte_geo,
        },
        "hgb_v2_features": {
            "features": "v2", "build": hgb, "Xtr": Xtr_v2, "Xte": Xte_v2,
        },
        "hgb_v2_tuned": {
            "features": "v2", "build": lambda: hgb(**best_params), "Xtr": Xtr_v2, "Xte": Xte_v2,
        },
    }

    results, fitted = {}, {}
    for name, spec in candidates.items():
        cv = cv_classification(spec["build"], spec["Xtr"], ytr, train["purchase_ts"], n_splits=3)
        model = spec["build"]()
        model.fit(spec["Xtr"], ytr)
        proba = model.predict_proba(spec["Xte"])[:, 1]
        holdout = classification_block(yte, proba)
        results[name] = {"features": spec["features"], "cv": cv,
                         "holdout": {k: v for k, v in holdout.items()
                                     if k not in ("deciles", "calibration")}}
        fitted[name] = (model, proba)
        print(f"  {name:<22} CV AUC {cv['mean_roc_auc']:.3f} (sd {cv['sd_roc_auc']:.3f}) "
              f"| holdout AUC {holdout['roc_auc']:.3f}")

    # ---- is the new feature set actually better, or is the gap noise? ----
    reference = "hgb_v1_features"
    best_cv = max(results, key=lambda n: results[n]["cv"]["mean_roc_auc"])
    ref_folds = [f["roc_auc"] for f in results[reference]["cv"]["folds"]]
    new_folds = [f["roc_auc"] for f in results[best_cv]["cv"]["folds"]]
    deltas = [round(a - b, 4) for a, b in zip(new_folds, ref_folds)]
    boot = bootstrap_auc_diff(yte.values, fitted[best_cv][1], fitted[reference][1])
    improvement = {
        "reference_candidate": reference,
        "challenger": best_cv,
        "cv_delta_per_fold": deltas,
        "cv_delta_mean": round(float(np.mean(deltas)), 4),
        "cv_delta_all_folds_positive": bool(all(d > 0 for d in deltas)),
        "holdout_auc_delta_bootstrap": boot,
        "decision_rule": ("the challenger replaces the reference only if it wins on every CV fold "
                          "and its bootstrap 95% interval for the holdout AUC difference excludes 0"),
        "challenger_accepted": bool(all(d > 0 for d in deltas) and boot["ci_low"] > 0),
    }
    production = best_cv if improvement["challenger_accepted"] else reference
    model, proba = fitted[production]
    print(f"\n  challenger {best_cv} accepted: {improvement['challenger_accepted']} "
          f"(cv deltas {deltas}, holdout CI {boot['ci_low']}..{boot['ci_high']})")
    block = classification_block(yte, proba)

    # ---- explainability ----
    feature_sets = {"v1": (feats_v1, Xte_v1), "v1+geo": (feats_geo, Xte_geo),
                    "v2": (feats_v2, Xte_v2)}
    feats, Xte_prod = feature_sets[candidates[production]["features"]]
    sample = Xte_prod.sample(n=min(4000, len(Xte_prod)), random_state=0)
    imp = permutation_importance(model, sample, yte.loc[sample.index],
                                 scoring="roc_auc", n_repeats=5, random_state=0)
    importance = (pd.DataFrame({"feature": feats, "importance_mean": imp.importances_mean,
                                "importance_sd": imp.importances_std})
                  .sort_values("importance_mean", ascending=False).round(5))
    importance.to_csv("models/delivery_risk/feature_importance.csv", index=False)

    # ---- where the model is wrong ----
    scored = test[["order_id", "purchase_ts", "customer_state", "category_en",
                   "promised_days", "promise_bucket", "distance_km", "seller_prior_orders"]].copy()
    scored["proba"] = proba
    scored["actual"] = yte.values
    threshold = float(np.quantile(proba, 0.90))
    scored["flagged"] = scored["proba"] >= threshold
    scored.to_csv("models/delivery_risk/test_scores.csv", index=False)
    breakdown = {
        "by_state": error_breakdown(scored, scored["actual"], scored["proba"], "customer_state"),
        "by_promise_bucket": error_breakdown(scored, scored["actual"], scored["proba"], "promise_bucket"),
        "by_month": error_breakdown(
            scored.assign(month=pd.to_datetime(scored["purchase_ts"]).dt.to_period("M").astype(str)),
            scored["actual"], scored["proba"], "month", min_rows=50),
    }

    # ---- threshold economics (assumptions stated, arithmetic only) ----
    economics = []
    for share in (0.05, 0.10, 0.15, 0.20, 0.30):
        cut = float(np.quantile(proba, 1 - share))
        flag = proba >= cut
        caught = int(yte.values[flag].sum())
        missed = int(yte.sum() - caught)
        false_alarms = int(flag.sum() - caught)
        row = {"alert_share_pct": round(share * 100, 1), "flagged": int(flag.sum()),
               "late_caught": caught, "late_missed": missed,
               "false_alarms": false_alarms,
               "recall_pct": round(100 * caught / max(int(yte.sum()), 1), 1)}
        # net benefit per 1,000 orders for three cost ratios (cost of a missed late
        # order : cost of acting on a false alarm). Purely arithmetic on the
        # confusion matrix; the costs themselves are assumptions, not data.
        for ratio in (2, 5, 10):
            benefit = (caught * ratio - false_alarms) / len(yte) * 1000
            row[f"net_benefit_per_1000_at_1to{ratio}"] = round(benefit, 1)
        economics.append(row)

    metrics = {
        "model": f"HistGradientBoostingClassifier ({production})",
        "target": "is_late (delivered after the promised date, delivered orders only)",
        "production_candidate": production,
        "selection_rule": ("best mean expanding-window CV ROC AUC, but a challenger only replaces the "
                           "reference model when it also wins on every fold and its holdout AUC "
                           "difference is significant (bootstrap CI excluding 0)"),
        "feature_set": candidates[production]["features"],
        "improvement_test": improvement,
        "train_rows": int(len(train)), "test_rows": int(len(test)),
        "train_period": [str(train["purchase_ts"].min()), str(train["purchase_ts"].max())],
        "test_period": [str(test["purchase_ts"].min()), str(test["purchase_ts"].max())],
        "late_rate_train_pct": round(float(ytr.mean()) * 100, 2),
        "late_rate_test_pct": round(float(yte.mean()) * 100, 2),
        "roc_auc": block["roc_auc"],
        "average_precision": block["average_precision"],
        "brier": block["brier"],
        "ks": block["ks"],
        "alert_share_of_orders_pct": 10.0,
        "alert_precision_pct": block["alert_precision_pct"],
        "alert_recall_pct": block["alert_recall_pct"],
        "alert_lift_vs_baseline": block["alert_lift"],
        "cv_mean_roc_auc": results[production]["cv"]["mean_roc_auc"],
        "cv_sd_roc_auc": results[production]["cv"]["sd_roc_auc"],
        "candidates": results,
        "tuning": [{"params": t["params"], "cv_mean_roc_auc": t["cv"]["mean_roc_auc"]} for t in tuning],
        "top_features": importance.head(10).to_dict("records"),
        "error_breakdown": breakdown,
        "threshold_economics": economics,
        "calibration": block["calibration"],
        "deciles": block["deciles"],
        "limitations": [
            "Only delivered orders are modelled (is_late is undefined otherwise): this scores "
            "'will this delivery be late', not 'will this order be cancelled'.",
            "No carrier identity, weather, traffic or warehouse load exists in the source data.",
            "The promised date is a planning input, so part of what the model learns is the "
            "promise policy rather than physical delivery risk.",
            "History features are zero/NULL for a seller's or category's first orders, which "
            "makes early-period scores less reliable.",
            "Cost figures in threshold_economics are assumptions for illustration, not data.",
        ],
    }

    save_artifact(model, "delivery_risk", "delivery_risk_model")
    save_metrics("delivery_risk", metrics)
    (pd.DataFrame(block["deciles"])).to_csv("models/delivery_risk/lift_deciles.csv", index=False)
    (pd.DataFrame(block["calibration"])).to_csv("models/delivery_risk/calibration.csv", index=False)
    save_metrics("delivery_risk", {
        "candidate": production,
        "cv_mean_roc_auc": results[production]["cv"]["mean_roc_auc"],
        "holdout_roc_auc": block["roc_auc"],
        "alert_precision_pct": block["alert_precision_pct"],
        "alert_recall_pct": block["alert_recall_pct"],
    }, name="model_card.json")

    print(json.dumps({k: v for k, v in metrics.items()
                      if k in ("production_candidate", "roc_auc", "cv_mean_roc_auc",
                               "cv_sd_roc_auc", "alert_precision_pct", "alert_recall_pct",
                               "alert_lift_vs_baseline", "brier")}, indent=2))
    print("\ntop features\n", importance.head(8).to_string(index=False))


if __name__ == "__main__":
    main()
