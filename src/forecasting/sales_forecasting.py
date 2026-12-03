"""Model 4 (V2) - Weekly revenue forecasting.

V1 trained a gradient-boosting model on lag features and scored it on the last
12 weeks, where it lost to the naive last-value baseline (WAPE 28.9% vs 20.4%).
That result stands. V2 changes the *evaluation*, which was the weak part:

* rolling-origin evaluation: four consecutive 12-week windows, not one;
* a wider candidate set, including seasonal naive and a damped Holt trend from
  statsmodels, so "the model loses" is a statement about a real field and not
  about one comparison;
* the winning method becomes the production forecaster, whatever it is. If that
  is a naive baseline, the project says so and ships the baseline.

    python -m src.forecasting.sales_forecasting
"""
from __future__ import annotations

import json
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from src.machine_learning.common import lag_features, load, save_artifact, save_metrics
from src.machine_learning.evaluation import (last_value, mean_of_last, rolling_origin,
                                             seasonal_naive, wape)

HORIZON = 12
FOLDS = 4
warnings.filterwarnings("ignore", category=UserWarning)


def gbm_forecaster(history: pd.Series, horizon: int) -> np.ndarray:
    """Recursive one-step-ahead GBM: each prediction becomes the next lag."""
    frame = lag_features(history.reset_index(drop=True))
    model = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.08, max_iter=300,
                                          random_state=42)
    model.fit(frame.drop(columns="y"), frame["y"])
    working = list(history.values)
    preds = []
    for _ in range(horizon):
        row = {}
        series = pd.Series(working)
        for lag in (1, 2, 3, 4, 8):
            row[f"lag_{lag}"] = series.iloc[-lag]
        row["roll_4"] = series.iloc[-4:].mean()
        row["roll_8"] = series.iloc[-8:].mean()
        step = float(model.predict(pd.DataFrame([row]))[0])
        preds.append(step)
        working.append(step)
    return np.array(preds)


def holt_forecaster(history: pd.Series, horizon: int) -> np.ndarray:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    try:
        fit = ExponentialSmoothing(history.values, trend="add", damped_trend=True,
                                   seasonal=None, initialization_method="estimated").fit()
        return np.asarray(fit.forecast(horizon), dtype=float)
    except Exception:  # noqa: BLE001 - fall back to the last value rather than crash
        return last_value(history, horizon)


def main() -> None:
    df = load("SELECT * FROM marts.mart_sales_series_enriched ORDER BY week_start")
    series = df.set_index("week_start")["revenue"].astype(float)

    forecasters = {
        "gbm_recursive": gbm_forecaster,
        "holt_damped": holt_forecaster,
        "last_value": last_value,
        "mean_4_weeks": mean_of_last,
        "seasonal_naive_52": seasonal_naive,
    }
    comparison = rolling_origin(series, forecasters, horizon=HORIZON, folds=FOLDS)
    best = comparison["best_model"]
    print(json.dumps({k: v["mean_wape"] for k, v in comparison["models"].items()}, indent=2))

    # Final holdout = the last window, scored with every method for the chart.
    history = series.iloc[: len(series) - HORIZON]
    actual = series.iloc[len(series) - HORIZON:].values
    predictions = {name: np.asarray(fn(history, HORIZON), dtype=float)
                   for name, fn in forecasters.items()}

    holdout = pd.DataFrame({"week_start": series.index[len(series) - HORIZON:], "actual": actual})
    for name, pred in predictions.items():
        holdout[name] = pred.round(2)
    holdout.to_csv("models/sales_forecasting/holdout_predictions.csv", index=False)

    best_wape = comparison["models"][best]["mean_wape"]
    naive_wape = comparison["models"]["last_value"]["mean_wape"]
    gbm_wape = comparison["models"]["gbm_recursive"]["mean_wape"]

    metrics = {
        "model": f"production forecaster: {best}",
        "target": "weekly revenue",
        "weeks_of_history": int(len(series)),
        "evaluation": "rolling origin, 4 folds x 12 weeks (no random split)",
        "horizon_weeks": HORIZON,
        "folds": FOLDS,
        "candidates": comparison["models"],
        "best_model": best,
        "best_mean_wape": best_wape,
        "gbm_mean_wape": gbm_wape,
        "last_value_mean_wape": naive_wape,
        "model_beats_baseline": bool(best != "last_value" and best_wape < naive_wape),
        "gbm_beats_baseline": bool(gbm_wape < naive_wape),
        # V1-compatible keys, measured on the final window so old dashboards keep working.
        "wape_model": round(wape(actual, predictions[best]), 2),
        "wape_last_value": round(wape(actual, predictions["last_value"]), 2),
        "wape_4week_mean": round(wape(actual, predictions["mean_4_weeks"]), 2),
        "wape_gbm": round(wape(actual, predictions["gbm_recursive"]), 2),
        "holdout_start": str(series.index[len(series) - HORIZON]),
        "holdout_end": str(series.index[-1]),
        "recommendation": (
            f"Use {best}. It wins the rolling-origin comparison with mean WAPE {best_wape:.1f}%. "
            + ("The gradient-boosting model does not beat the naive baseline and is not shipped "
               "as the production forecaster."
               if not metrics_gbm_wins(gbm_wape, naive_wape) else
               "The gradient-boosting model beats the naive baseline and is kept as a candidate.")
        ),
        "limitations": [
            "87 weeks of history is barely one annual cycle; seasonality cannot be estimated.",
            "No marketing, price, holiday or macro regressors exist for the real data.",
            "Short horizons only (2-6 weeks); longer horizons are scenarios, not forecasts.",
            "Revenue is measured on purchase date, so late-arriving order adjustments are ignored.",
        ],
    }

    # The production artefact is whatever won: for the GBM that is a fitted model,
    # for a naive method there is nothing to serialise and the recipe is the model.
    if best == "gbm_recursive":
        frame = lag_features(series)
        model = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.08, max_iter=300,
                                              random_state=42)
        model.fit(frame.drop(columns="y"), frame["y"])
        save_artifact(model, "sales_forecasting", "weekly_revenue_model")
    else:
        save_artifact({"method": best, "horizon_weeks": HORIZON,
                       "note": "rule-based forecaster; no parameters to store"},
                      "sales_forecasting", "weekly_revenue_model")

    save_metrics("sales_forecasting", metrics)
    save_metrics("sales_forecasting", {
        "best_model": best, "best_mean_wape": best_wape,
        "gbm_mean_wape": gbm_wape, "last_value_mean_wape": naive_wape,
        "beats_baseline": metrics["model_beats_baseline"],
    }, name="model_card.json")
    print(json.dumps({k: metrics[k] for k in ("best_model", "best_mean_wape", "gbm_mean_wape",
                                              "last_value_mean_wape", "model_beats_baseline")},
                     indent=2))


def metrics_gbm_wins(gbm_wape: float, naive_wape: float) -> bool:
    return bool(gbm_wape < naive_wape)


if __name__ == "__main__":
    main()
