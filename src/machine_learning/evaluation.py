"""Evaluation utilities shared by every model in the V2 layer.

The V1 scripts each reported a single holdout number. That is enough to avoid
lying, but not enough to know whether a number is stable. This module adds the
three things the V2 brief asks for:

* expanding-window cross-validation for time-ordered data (never random KFold:
  a random split on time-ordered data leaks the future into the training set);
* calibration and lift tables, so a probability can be read as a probability;
* rolling-origin evaluation for forecasts, which scores a model on several
  future windows instead of one lucky (or unlucky) holdout.

Nothing here trains a model; it only measures one.
"""
from __future__ import annotations

from typing import Callable, Iterable, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, brier_score_loss,
                             mean_absolute_error, mean_squared_error,
                             r2_score, roc_auc_score)
from scipy.stats import spearmanr


# --------------------------------------------------------------------------- #
# splits
# --------------------------------------------------------------------------- #
def expanding_folds(dates: pd.Series, n_splits: int = 4,
                    min_train_frac: float = 0.4) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding-window folds for time-ordered rows.

    The timeline is cut into ``n_splits`` consecutive validation blocks that
    follow an initial training block. Fold *i* trains on everything before its
    block and validates on the block, so the model is always scored on data that
    did not exist when it was fitted.
    """
    order = np.argsort(pd.to_datetime(dates).values, kind="mergesort")
    n = len(order)
    first_val = int(n * min_train_frac)
    block = (n - first_val) // n_splits
    if block <= 0:
        raise ValueError("not enough rows for the requested number of folds")
    folds = []
    for i in range(n_splits):
        start = first_val + i * block
        end = n if i == n_splits - 1 else start + block
        folds.append((order[:start], order[start:end]))
    return folds


def cv_classification(build_model: Callable[[], object], X, y, dates,
                      n_splits: int = 4) -> dict:
    """Run expanding-window CV for a classifier; return per-fold and summary AUC/AP."""
    y = pd.Series(y).reset_index(drop=True)
    rows = []
    for fold, (tr, va) in enumerate(expanding_folds(pd.Series(dates), n_splits), start=1):
        model = build_model()
        model.fit(X.iloc[tr], y.iloc[tr])
        proba = model.predict_proba(X.iloc[va])[:, 1]
        rows.append({
            "fold": fold,
            "train_rows": int(len(tr)),
            "valid_rows": int(len(va)),
            "valid_from": str(pd.to_datetime(pd.Series(dates).iloc[va]).min().date()),
            "valid_to": str(pd.to_datetime(pd.Series(dates).iloc[va]).max().date()),
            "positive_rate_pct": round(float(y.iloc[va].mean()) * 100, 2),
            "roc_auc": round(float(roc_auc_score(y.iloc[va], proba)), 4),
            "average_precision": round(float(average_precision_score(y.iloc[va], proba)), 4),
        })
    aucs = [r["roc_auc"] for r in rows]
    aps = [r["average_precision"] for r in rows]
    return {
        "folds": rows,
        "mean_roc_auc": round(float(np.mean(aucs)), 4),
        "sd_roc_auc": round(float(np.std(aucs, ddof=1)) if len(aucs) > 1 else 0.0, 4),
        "min_roc_auc": round(float(np.min(aucs)), 4),
        "max_roc_auc": round(float(np.max(aucs)), 4),
        "mean_average_precision": round(float(np.mean(aps)), 4),
    }


def cv_regression(build_model: Callable[[], object], X, y, dates,
                  n_splits: int = 4) -> dict:
    y = pd.Series(y).reset_index(drop=True)
    rows = []
    for fold, (tr, va) in enumerate(expanding_folds(pd.Series(dates), n_splits), start=1):
        model = build_model()
        model.fit(X.iloc[tr], y.iloc[tr])
        pred = np.clip(model.predict(X.iloc[va]), 0, None)
        rows.append({
            "fold": fold,
            "valid_rows": int(len(va)),
            "mae": round(float(mean_absolute_error(y.iloc[va], pred)), 3),
            "r2": round(float(r2_score(y.iloc[va], pred)), 4),
        })
    return {"folds": rows,
            "mean_mae": round(float(np.mean([r["mae"] for r in rows])), 3),
            "mean_r2": round(float(np.mean([r["r2"] for r in rows])), 4)}


# --------------------------------------------------------------------------- #
# classification diagnostics
# --------------------------------------------------------------------------- #
def calibration_table(y_true: Sequence, proba: Sequence, bins: int = 10) -> list[dict]:
    """Predicted vs observed rate per probability bin - the honest reliability read."""
    df = pd.DataFrame({"y": np.asarray(y_true), "p": np.asarray(proba)})
    df["bin"] = pd.qcut(df["p"], q=bins, duplicates="drop")
    table = (df.groupby("bin", observed=True)
               .agg(rows=("y", "size"), mean_predicted=("p", "mean"), observed_rate=("y", "mean"))
               .reset_index())
    table["mean_predicted"] = table["mean_predicted"].round(4)
    table["observed_rate"] = table["observed_rate"].round(4)
    table["bin"] = table["bin"].astype(str)
    return table.to_dict("records")


def decile_table(y_true: Sequence, proba: Sequence) -> list[dict]:
    """Lift by predicted-risk decile (decile 1 = highest risk)."""
    df = pd.DataFrame({"y": np.asarray(y_true), "p": np.asarray(proba)})
    df["decile"] = pd.qcut(df["p"].rank(method="first", ascending=False), 10,
                           labels=range(1, 11)).astype(int)
    base = df["y"].mean()
    out = (df.groupby("decile")
             .agg(rows=("y", "size"), positives=("y", "sum"), mean_predicted=("p", "mean"))
             .reset_index())
    out["precision"] = (out["positives"] / out["rows"]).round(4)
    out["lift"] = (out["precision"] / base).round(2) if base else 0.0
    out["recall"] = (out["positives"] / df["y"].sum()).round(4) if df["y"].sum() else 0.0
    return out.to_dict("records")


def ks_statistic(y_true: Sequence, proba: Sequence) -> float:
    y = np.asarray(y_true)
    p = np.asarray(proba)
    order = np.argsort(p)
    y = y[order]
    cum_pos = np.cumsum(y) / max(y.sum(), 1)
    cum_neg = np.cumsum(1 - y) / max((1 - y).sum(), 1)
    return round(float(np.max(np.abs(cum_pos - cum_neg))), 4)


def classification_block(y_true: Sequence, proba: Sequence,
                         alert_share: float = 0.10) -> dict:
    """Everything needed to judge a classifier, in one dict."""
    y = np.asarray(y_true).astype(int)
    p = np.asarray(proba, dtype=float)
    threshold = float(np.quantile(p, 1 - alert_share))
    flagged = p >= threshold
    base = float(y.mean())
    precision = float(y[flagged].mean()) if flagged.any() else 0.0
    recall = float(y[flagged].sum() / y.sum()) if y.sum() else 0.0
    return {
        "rows": int(len(y)),
        "positive_rate_pct": round(base * 100, 2),
        "roc_auc": round(float(roc_auc_score(y, p)), 4),
        "average_precision": round(float(average_precision_score(y, p)), 4),
        "brier": round(float(brier_score_loss(y, p)), 4),
        "ks": ks_statistic(y, p),
        "alert_share_pct": round(alert_share * 100, 1),
        "alert_threshold": round(threshold, 4),
        "alert_precision_pct": round(precision * 100, 1),
        "alert_recall_pct": round(recall * 100, 1),
        "alert_lift": round(precision / base, 2) if base else None,
        "deciles": decile_table(y, p),
        "calibration": calibration_table(y, p),
    }


def error_breakdown(df: pd.DataFrame, y_true: Sequence, proba: Sequence,
                    by: str, alert_share: float = 0.10, min_rows: int = 200) -> list[dict]:
    """Where the model is wrong: precision/recall per segment (state, month, ...)."""
    frame = df.copy()
    frame["_y"] = np.asarray(y_true).astype(int)
    frame["_p"] = np.asarray(proba, dtype=float)
    threshold = float(np.quantile(frame["_p"], 1 - alert_share))
    frame["_flag"] = frame["_p"] >= threshold
    rows = []
    for key, group in frame.groupby(by, dropna=False):
        if len(group) < min_rows:
            continue
        flagged = group["_flag"]
        rows.append({
            by: str(key),
            "rows": int(len(group)),
            "actual_late_rate_pct": round(float(group["_y"].mean()) * 100, 2),
            "mean_score": round(float(group["_p"].mean()), 4),
            "flagged_pct": round(float(flagged.mean()) * 100, 1),
            "precision_pct": round(float(group.loc[flagged, "_y"].mean()) * 100, 1) if flagged.any() else None,
            "recall_pct": round(float(group.loc[flagged, "_y"].sum() / max(group["_y"].sum(), 1)) * 100, 1),
        })
    return sorted(rows, key=lambda r: -r["rows"])


# --------------------------------------------------------------------------- #
# regression diagnostics
# --------------------------------------------------------------------------- #
def regression_block(y_true: Sequence, pred: Sequence, baseline: Sequence | None = None) -> dict:
    y = np.asarray(y_true, dtype=float)
    p = np.asarray(pred, dtype=float)
    out = {
        "rows": int(len(y)),
        "mean_actual": round(float(y.mean()), 3),
        "mean_predicted": round(float(p.mean()), 3),
        "mae": round(float(mean_absolute_error(y, p)), 3),
        "rmse": round(float(np.sqrt(mean_squared_error(y, p))), 3),
        "r2": round(float(r2_score(y, p)), 4),
        "spearman": round(float(spearmanr(y, p).statistic), 4) if len(y) > 2 else None,
    }
    if baseline is not None:
        b = np.asarray(baseline, dtype=float)
        out["mae_baseline"] = round(float(mean_absolute_error(y, b)), 3)
        out["beats_baseline"] = bool(out["mae"] < out["mae_baseline"])
    if y.sum() > 0:
        order = np.argsort(-p)
        top = order[: max(1, int(len(order) * 0.10))]
        out["top10pct_capture_pct"] = round(float(y[top].sum() / y.sum()) * 100, 2)
    return out


# --------------------------------------------------------------------------- #
# forecasting
# --------------------------------------------------------------------------- #
def wape(actual: np.ndarray, predicted: np.ndarray) -> float:
    denom = np.abs(actual).sum()
    return float(np.abs(actual - predicted).sum() / denom * 100) if denom else float("nan")


def rolling_origin(series: pd.Series, forecasters: dict[str, Callable[[pd.Series, int], np.ndarray]],
                   horizon: int, folds: int = 4) -> dict:
    """Score several forecasters on several consecutive future windows.

    ``forecasters`` maps a name to ``f(history, horizon) -> np.ndarray``. Every
    forecaster sees exactly the same history and the same future in each fold,
    so the comparison is fair by construction.
    """
    values = pd.Series(series).astype(float).reset_index(drop=True)
    n = len(values)
    first_test = n - horizon * folds
    if first_test <= max(10, horizon):
        raise ValueError("series too short for the requested folds")
    per_fold = {name: [] for name in forecasters}
    for fold in range(folds):
        start = first_test + fold * horizon
        end = start + horizon
        history = values.iloc[:start]
        actual = values.iloc[start:end].values
        for name, fn in forecasters.items():
            pred = np.asarray(fn(history, horizon), dtype=float)
            per_fold[name].append({
                "fold": fold + 1,
                "from": str(start), "to": str(end - 1),
                "wape": round(wape(actual, pred), 2),
            })
    summary = {}
    for name, rows in per_fold.items():
        scores = [r["wape"] for r in rows]
        summary[name] = {
            "mean_wape": round(float(np.mean(scores)), 2),
            "sd_wape": round(float(np.std(scores, ddof=1)) if len(scores) > 1 else 0.0, 2),
            "folds": rows,
        }
    best = min(summary, key=lambda k: summary[k]["mean_wape"])
    return {"horizon": horizon, "folds": folds, "models": summary, "best_model": best}


def seasonal_naive(history: pd.Series, horizon: int, season: int = 52) -> np.ndarray:
    """Repeat the value from the same week last season; fall back to the mean."""
    hist = list(history.values)
    if len(hist) >= season:
        tail = hist[-season:]
        return np.array([tail[i % season] for i in range(horizon)], dtype=float)
    return np.repeat(np.mean(hist[-min(len(hist), 8):]), horizon)


def last_value(history: pd.Series, horizon: int) -> np.ndarray:
    return np.repeat(float(history.iloc[-1]), horizon)


def mean_of_last(history: pd.Series, horizon: int, window: int = 4) -> np.ndarray:
    return np.repeat(float(history.iloc[-window:].mean()), horizon)


def bootstrap_auc_diff(y_true: Sequence, proba_a: Sequence, proba_b: Sequence,
                       n_boot: int = 1000, seed: int = 7) -> dict:
    """Bootstrap the AUC difference (a minus b) on the same holdout rows.

    A single holdout AUC can move by several points between resamples. Before
    claiming that a new model is better, the gap has to survive resampling.
    """
    y = np.asarray(y_true).astype(int)
    a = np.asarray(proba_a, dtype=float)
    b = np.asarray(proba_b, dtype=float)
    rng = np.random.default_rng(seed)
    n = len(y)
    diffs = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        if y[idx].min() == y[idx].max():
            continue
        diffs.append(roc_auc_score(y[idx], a[idx]) - roc_auc_score(y[idx], b[idx]))
    diffs = np.asarray(diffs)
    return {
        "mean_diff": round(float(diffs.mean()), 4),
        "ci_low": round(float(np.percentile(diffs, 2.5)), 4),
        "ci_high": round(float(np.percentile(diffs, 97.5)), 4),
        "share_a_better": round(float((diffs > 0).mean()), 3),
        "resamples": int(len(diffs)),
    }
