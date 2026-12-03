"""Model 6 (V2) - Customer value over the 180 days after the first order.

The V1 model reported MAE R$7.96 against a "naive" baseline that assumed every
customer spends their first order value again (MAE R$126). That baseline is a
strawman: because 97% of customers spend nothing more, predicting zero for
everyone has an MAE equal to the mean future revenue (about R$4.50) and beats
the model outright. V2 puts that zero-baseline in the table, so the reader can
see it.

What the model can honestly do is *rank* customers by expected future value. It
cannot forecast the value of an individual customer, and the script says so.

Candidates
----------
* zero            - predict no future revenue (the honest floor)
* repeat_value    - assume every customer spends their first order value again
* hgb_direct      - gradient boosting straight on the target
* hurdle          - P(repeat) x E(spend | repeat), the classic two-part model

    python -m src.machine_learning.clv_estimation
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error

from src.machine_learning.common import load, save_artifact, save_metrics
from src.machine_learning.evaluation import (classification_block, cv_regression,
                                             regression_block)

SPLIT = "2018-02-01"
NUMERIC = ["first_order_value", "first_order_freight", "item_lines", "max_installments",
           "purchase_month", "purchase_dow", "purchase_hour", "promised_days"]
CATEGORICAL = ["customer_state", "first_category", "primary_payment_type"]


def prepare() -> pd.DataFrame:
    df = load("SELECT * FROM marts.mart_churn_features_v2")
    df["log_first_value"] = np.log1p(df["first_order_value"])
    for col in CATEGORICAL:
        df[col] = df[col].fillna("unknown").astype(str).astype("category")
    return df.sort_values("first_order_ts").reset_index(drop=True)


def main() -> None:
    df = prepare()
    train = df[df["first_order_ts"] < pd.Timestamp(SPLIT)].copy()
    test = df[df["first_order_ts"] >= pd.Timestamp(SPLIT)].copy()
    feats = NUMERIC + CATEGORICAL + ["log_first_value"]

    ytr = train["future_180d_revenue"].astype(float)
    yte = test["future_180d_revenue"].astype(float).values

    direct = HistGradientBoostingRegressor(max_depth=4, learning_rate=0.05, max_iter=300,
                                           categorical_features="from_dtype", random_state=42)
    direct.fit(train[feats], np.log1p(ytr))
    pred_direct = np.clip(np.expm1(direct.predict(test[feats])), 0, None)

    # Hurdle: P(repeat) from a classifier, spend-among-repeaters from a regressor.
    clf = HistGradientBoostingClassifier(max_depth=4, learning_rate=0.05, max_iter=300,
                                         categorical_features="from_dtype", random_state=42)
    clf.fit(train[feats], train["repeated_180d"].astype(int))
    p_repeat = clf.predict_proba(test[feats])[:, 1]
    repeaters = train[train["repeated_180d"].astype(bool)]
    spend_model = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=200,
                                                categorical_features="from_dtype",
                                                random_state=42)
    spend_model.fit(repeaters[feats], np.log1p(repeaters["future_180d_revenue"].astype(float)))
    spend_given_repeat = np.clip(np.expm1(spend_model.predict(test[feats])), 0, None)
    pred_hurdle = p_repeat * spend_given_repeat

    candidates = {
        "zero": np.zeros_like(yte),
        "repeat_value": test["first_order_value"].values.astype(float),
        "hgb_direct": pred_direct,
        "hurdle": pred_hurdle,
    }
    table = {}
    for name, pred in candidates.items():
        block = regression_block(yte, pred, baseline=candidates["zero"])
        # ranking quality: does the score put the future spenders at the top?
        block["top10pct_capture_pct"] = round(
            float(yte[np.argsort(-pred)[: max(1, len(pred) // 10)]].sum() / yte.sum()) * 100, 2
        ) if yte.sum() else 0.0
        table[name] = block

    best_by_mae = min(table, key=lambda n: table[n]["mae"])
    cv = cv_regression(
        lambda: HistGradientBoostingRegressor(max_depth=4, learning_rate=0.05, max_iter=200,
                                              categorical_features="from_dtype", random_state=42),
        train[feats], np.log1p(ytr), train["first_order_ts"], n_splits=3)

    metrics = {
        "model": "180-day customer value (hurdle: P(repeat) x E[spend | repeat])",
        "target": "revenue in the 180 days after the first order",
        "split": SPLIT,
        "train_period": [str(train["first_order_ts"].min()), str(train["first_order_ts"].max())],
        "test_period": [str(test["first_order_ts"].min()), str(test["first_order_ts"].max())],
        "train_rows": int(len(train)), "test_rows": int(len(test)),
        "mean_actual_180d_revenue": round(float(yte.mean()), 2),
        "share_of_customers_with_future_revenue_pct": round(float((yte > 0).mean()) * 100, 2),
        "candidates": table,
        "best_by_mae": best_by_mae,
        "cv": cv,
        "mae": table["hurdle"]["mae"],
        "mae_naive_baseline": table["repeat_value"]["mae"],
        "mae_zero_baseline": table["zero"]["mae"],
        "r2": table["hurdle"]["r2"],
        "top10pct_capture_of_future_revenue_pct": table["hurdle"]["top10pct_capture_pct"],
        "production_candidate": "hurdle" if table["hurdle"]["mae"] <= table["zero"]["mae"] else "zero",
        "decision": {
            "use_for_value_forecast": bool(table["hurdle"]["mae"] < table["zero"]["mae"]),
            "use_for_ranking": table["hurdle"]["top10pct_capture_pct"] > 15,
            "rule": ("value forecasts need MAE below the zero baseline; ranking needs the top decile "
                     "to capture clearly more than 10% of future revenue"),
        },
        "limitations": [
            "Target is a 180-day window, not a lifetime: true CLV needs years of history.",
            "97% of customers buy once, so most of the target is zero and MAE is dominated by zeros.",
            "Costs are synthetic, so this is revenue-based value, not profit-based value.",
            "Censoring: customers acquired late in the window cannot show a full 180 days.",
        ],
    }

    save_artifact(direct, "clv_estimation", "clv_180d_direct_model")
    save_artifact(clf, "clv_estimation", "clv_180d_repeat_classifier")
    save_artifact(spend_model, "clv_estimation", "clv_180d_spend_model")
    save_metrics("clv_estimation", metrics)
    save_metrics("clv_estimation", {
        "candidate": metrics["production_candidate"], "mae": metrics["mae"],
        "mae_zero_baseline": metrics["mae_zero_baseline"], "r2": metrics["r2"],
    }, name="model_card.json")

    scored = test[["customer_key", "first_order_ts", "customer_state", "first_category"]].copy()
    scored["p_repeat"] = p_repeat.round(4)
    scored["expected_180d_value"] = pred_hurdle.round(2)
    scored["actual_180d_value"] = yte
    scored.to_csv("models/clv_estimation/test_scores.csv", index=False)

    print(json.dumps({k: v for k, v in table.items()}, indent=2))
    print(json.dumps(metrics["decision"], indent=2))


if __name__ == "__main__":
    main()
