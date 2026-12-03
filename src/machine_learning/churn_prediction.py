"""Model 3 (V2) - Repeat-purchase propensity, the honest version of "churn".

Framing (unchanged from V1, because the data has not changed)
-------------------------------------------------------------
97% of Olist customers never place a second order, so "will this active customer
churn?" is not a question this data can answer: there is no active relationship
to lose. The label used is

    did this customer place a second order within 180 days of the first one?

and the features are only what is known at the first order. That makes it a
targeting model: which newly acquired customers look like repeaters.

What changed in V2
------------------
* the logistic baseline from V1 is now a *candidate*, not a footnote: in V1 it
  scored better than the gradient-boosting model and that was reported but not
  acted on;
* expanding-window cross-validation next to the holdout;
* distance between customer and seller as an extra feature, to test the
  hypothesis that far-away customers repeat less;
* calibration and lift deciles, plus an explicit ship / do-not-ship decision.

    python -m src.machine_learning.churn_prediction
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from src.machine_learning.common import load, save_artifact, save_metrics
from src.machine_learning.evaluation import (bootstrap_auc_diff, classification_block,
                                             cv_classification, decile_table)

SPLIT = "2018-02-01"
NUMERIC = ["first_order_value", "first_order_freight", "item_lines", "max_installments",
           "purchase_month", "purchase_dow", "purchase_hour", "promised_days"]
CATEGORICAL = ["customer_state", "first_category", "primary_payment_type"]


def prepare() -> pd.DataFrame:
    df = load("SELECT * FROM marts.mart_churn_features_v2")
    df["log_first_value"] = np.log1p(df["first_order_value"])
    df["no_geo_match"] = df["no_geo_match"].astype(int)
    for col in CATEGORICAL:
        df[col] = df[col].fillna("unknown").astype(str)
    return df.sort_values("first_order_ts").reset_index(drop=True)


def main() -> None:
    df = prepare()
    train = df[df["first_order_ts"] < pd.Timestamp(SPLIT)].copy()
    test = df[df["first_order_ts"] >= pd.Timestamp(SPLIT)].copy()

    feats_v1 = NUMERIC + CATEGORICAL + ["log_first_value"]
    feats_geo = feats_v1 + ["distance_km", "no_geo_match"]

    def hgb(**over):
        params = dict(max_depth=4, learning_rate=0.05, max_iter=300,
                      categorical_features="from_dtype", random_state=42)
        params.update(over)
        return HistGradientBoostingClassifier(**params)

    def logistic():
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                             LogisticRegression(max_iter=2000, class_weight="balanced"))

    def dtypes(frame, cols):
        out = frame.copy()
        for c in cols:
            out[c] = out[c].astype("category")
        return out

    Xtr_v1, Xte_v1 = dtypes(train[feats_v1], CATEGORICAL), dtypes(test[feats_v1], CATEGORICAL)
    Xtr_geo, Xte_geo = dtypes(train[feats_geo], CATEGORICAL), dtypes(test[feats_geo], CATEGORICAL)
    ytr, yte = train["repeated_180d"].astype(int), test["repeated_180d"].astype(int)

    candidates = {
        "logistic_v1_features": (lambda: logistic(), train[NUMERIC + ["log_first_value"]],
                                 test[NUMERIC + ["log_first_value"]]),
        "hgb_v1_features": (hgb, Xtr_v1, Xte_v1),
        "hgb_geo_features": (hgb, Xtr_geo, Xte_geo),
    }

    results, probas = {}, {}
    for name, (build, Xtr, Xte) in candidates.items():
        cv = cv_classification(build, Xtr, ytr, train["first_order_ts"], n_splits=3)
        model = build()
        model.fit(Xtr, ytr)
        proba = model.predict_proba(Xte)[:, 1]
        probas[name] = proba
        block = classification_block(yte, proba)
        results[name] = {"cv": cv, "holdout": {k: v for k, v in block.items()
                                               if k not in ("deciles", "calibration")}}
        print(f"  {name:<24} CV AUC {cv['mean_roc_auc']:.3f} | holdout AUC {block['roc_auc']:.3f} "
              f"AP {block['average_precision']:.3f} | top-decile lift "
              f"{block['deciles'][0]['lift']:.2f}x")

    best = max(results, key=lambda n: results[n]["cv"]["mean_roc_auc"])
    reference = "hgb_v1_features"
    boot = bootstrap_auc_diff(yte.values, probas[best], probas[reference])
    base_rate = float(yte.mean())
    block = classification_block(yte, probas[best])

    # A model is only worth shipping if it beats the base rate by enough to
    # change who gets a retention offer. 1.5x lift on a 3% base does not.
    ship = bool(block["alert_lift"] and block["alert_lift"] >= 2.0 and boot["ci_low"] > 0)

    metrics = {
        "model": f"repeat propensity ({best})",
        "target": "repeated_180d - second order within 180 days of the first",
        "split": SPLIT,
        "train_period": [str(train["first_order_ts"].min()), str(train["first_order_ts"].max())],
        "test_period": [str(test["first_order_ts"].min()), str(test["first_order_ts"].max())],
        "train_rows": int(len(train)), "test_rows": int(len(test)),
        "positive_rate_train_pct": round(float(ytr.mean()) * 100, 2),
        "positive_rate_test_pct": round(base_rate * 100, 2),
        "production_candidate": best,
        "roc_auc": block["roc_auc"],
        "average_precision": block["average_precision"],
        "brier": block["brier"],
        "top10pct_precision_pct": round(block["deciles"][0]["precision"] * 100, 2),
        "top10pct_recall_pct": round(block["deciles"][0]["recall"] * 100, 2),
        "lift_at_top10pct": block["deciles"][0]["lift"],
        "baseline_logistic_roc_auc": results["logistic_v1_features"]["holdout"]["roc_auc"],
        "candidates": results,
        "challenger_vs_reference": {"challenger": best, "reference": reference,
                                    "holdout_auc_difference": boot},
        "decision": {
            "ship": ship,
            "rule": "ship only with top-decile lift >= 2.0 and a significant holdout AUC gain",
            "recommendation": (
                "Do not use this model to decide who gets a retention offer on its own. "
                "Use the RFM segments for targeting and keep this score as a weak ranking "
                "signal inside an experiment."
                if not ship else
                "Ship as a targeting score: top decile carries at least twice the base repeat rate."
            ),
        },
        "deciles": decile_table(yte, probas[best]),
        "calibration": block["calibration"],
        "limitations": [
            "Only 3.1% of customers repeat, so the positive class is tiny and precision stays low.",
            "First-order attributes carry weak signal; the honest lift is around 1.5x, not 3x.",
            "180 days is an arbitrary horizon chosen to keep a clean time-based holdout.",
            "No marketing-contact data exists, so campaign uplift cannot be measured.",
            "A true churn model needs a subscription or an active-account concept, which this "
            "marketplace does not have.",
        ],
    }

    model = candidates[best][0]()
    model.fit(candidates[best][1], ytr)
    save_artifact(model, "churn_prediction", "repeat_propensity_model")
    save_metrics("churn_prediction", metrics)
    (pd.DataFrame(metrics["deciles"])).to_csv("models/churn_prediction/lift_deciles.csv", index=False)
    save_metrics("churn_prediction", {
        "candidate": best, "roc_auc": block["roc_auc"], "average_precision": block["average_precision"],
        "lift_at_top10pct": block["deciles"][0]["lift"], "ship": ship,
    }, name="model_card.json")
    print(json.dumps({k: metrics[k] for k in ("production_candidate", "roc_auc",
                                              "average_precision", "lift_at_top10pct")}, indent=2))
    print(json.dumps(metrics["decision"], indent=2))


if __name__ == "__main__":
    main()
