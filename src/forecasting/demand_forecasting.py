"""Model 5 (V2) - Demand forecasting by category.

SKU-level demand is not modelled: most products sell a handful of units in
total, so a SKU series is noise dressed up as a model. Category level is the
lowest level this dataset supports.

V2 changes the evaluation, not the story: rolling-origin folds per category and
a seasonal-naive contender next to the 4-week mean, so a category model has to
beat two honest baselines instead of one.

    python -m src.forecasting.demand_forecasting
"""
from __future__ import annotations

import json
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from src.machine_learning.common import lag_features, load, save_artifact, save_metrics
from src.machine_learning.evaluation import (last_value, mean_of_last, rolling_origin,
                                             seasonal_naive)

HORIZON = 8
FOLDS = 3
MIN_WEEKS = 30
warnings.filterwarnings("ignore", category=UserWarning)


def gbm_forecaster(history: pd.Series, horizon: int) -> np.ndarray:
    frame = lag_features(history.reset_index(drop=True))
    if len(frame) < 15:
        return mean_of_last(history, horizon)
    model = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.08, max_iter=200,
                                          random_state=42)
    model.fit(frame.drop(columns="y"), frame["y"])
    working = list(history.values)
    preds = []
    for _ in range(horizon):
        series = pd.Series(working)
        row = {f"lag_{lag}": series.iloc[-lag] for lag in (1, 2, 3, 4, 8)}
        row["roll_4"] = series.iloc[-4:].mean()
        row["roll_8"] = series.iloc[-8:].mean()
        step = max(0.0, float(model.predict(pd.DataFrame([row]))[0]))
        preds.append(step)
        working.append(step)
    return np.array(preds)


def main() -> None:
    df = load("SELECT * FROM marts.mart_demand_series ORDER BY week_start")
    forecasters = {"gbm_recursive": gbm_forecaster, "mean_4_weeks": mean_of_last,
                   "last_value": last_value, "seasonal_naive_52": seasonal_naive}

    rows = []
    best_by_category = {}
    for category, group in df.groupby("category_en"):
        series = group.set_index("week_start")["units"].astype(float)
        if len(series) < MIN_WEEKS or len(series) < HORIZON * FOLDS + 15:
            continue
        comparison = rolling_origin(series, forecasters, horizon=HORIZON, folds=FOLDS)
        scores = {name: v["mean_wape"] for name, v in comparison["models"].items()}
        winner = min(scores, key=scores.get)
        best_by_category[category] = winner
        rows.append({
            "category_en": category,
            "weeks": int(len(series)),
            "units_total": int(series.sum()),
            "winner": winner,
            **{f"wape_{name}": value for name, value in scores.items()},
            "gbm_beats_mean4": bool(scores["gbm_recursive"] < scores["mean_4_weeks"]),
            "gbm_beats_best_baseline": bool(scores["gbm_recursive"] <= min(
                scores["mean_4_weeks"], scores["last_value"], scores["seasonal_naive_52"])),
        })

    table = pd.DataFrame(rows).sort_values("wape_gbm_recursive")
    table.to_csv("models/demand_prediction/demand_forecast_scores.csv", index=False)

    # Persist the model for the category with the most units, so the app has an artefact.
    top_category = df.groupby("category_en")["units"].sum().idxmax()
    top_series = df[df["category_en"] == top_category].set_index("week_start")["units"].astype(float)
    frame = lag_features(top_series)
    model = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.08, max_iter=200,
                                          random_state=42)
    model.fit(frame.drop(columns="y"), frame["y"])
    save_artifact(model, "demand_prediction", "top_category_demand_model")

    metrics = {
        "model": "per-category weekly units (rolling-origin comparison)",
        "categories_modelled": int(len(table)),
        "horizon_weeks": HORIZON,
        "folds": FOLDS,
        "evaluation": "rolling origin per category, 3 folds x 8 weeks",
        "median_wape_model": round(float(table["wape_gbm_recursive"].median()), 2),
        "median_wape_baseline": round(float(table["wape_mean_4_weeks"].median()), 2),
        "median_wape_last_value": round(float(table["wape_last_value"].median()), 2),
        "median_wape_seasonal_naive": round(float(table["wape_seasonal_naive_52"].median()), 2),
        "categories_beating_baseline": int(table["gbm_beats_mean4"].sum()),
        "categories_beating_all_baselines": int(table["gbm_beats_best_baseline"].sum()),
        "winners": {k: int(v) for k, v in table["winner"].value_counts().items()},
        "best_category": top_category,
        "recommendation": (
            "Use the per-category winner rather than one method for every category: "
            f"{table['winner'].value_counts().idxmax()} wins in "
            f"{int(table['winner'].value_counts().max())} of {len(table)} categories. "
            "Where the GBM loses, the baseline is the production choice."
        ),
        "limitations": [
            "Category level only: SKU-level series are too sparse to model honestly.",
            "No promotion, stock or price-change history exists in the source data.",
            "8-week horizon with 3 folds: the comparison is short and should be re-run quarterly.",
            "Category mix shifts (new categories entering) are not modelled.",
        ],
    }
    save_metrics("demand_prediction", metrics)
    save_metrics("demand_prediction", {
        "median_wape_model": metrics["median_wape_model"],
        "median_wape_baseline": metrics["median_wape_baseline"],
        "categories_beating_baseline": metrics["categories_beating_baseline"],
    }, name="model_card.json")
    print(json.dumps(metrics, indent=2))
    print(table[["category_en", "winner", "wape_gbm_recursive", "wape_mean_4_weeks",
                 "wape_seasonal_naive_52"]].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
