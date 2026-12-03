"""Shared helpers for the modelling layer: loading, splitting, metrics, saving."""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.utils import db
from src.utils.config import MODELS_DIR


def load(sql: str) -> pd.DataFrame:
    return db.to_df(sql)


def save_artifact(model, area: str, name: str) -> Path:
    folder = MODELS_DIR / area
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.joblib"
    joblib.dump(model, path)
    return path


def save_metrics(area: str, metrics: dict, name: str = "metrics.json") -> Path:
    folder = MODELS_DIR / area
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(json.dumps(metrics, indent=2, default=str))
    return path


def wape(actual: np.ndarray, predicted: np.ndarray) -> float:
    """Weighted absolute percentage error - stable when actuals include zeros."""
    denom = np.abs(actual).sum()
    return float(np.abs(actual - predicted).sum() / denom * 100) if denom else float("nan")


def mape(actual: np.ndarray, predicted: np.ndarray) -> float:
    mask = actual != 0
    return float(np.mean(np.abs((actual[mask] - predicted[mask]) / actual[mask])) * 100)


def lag_features(series: pd.Series, lags: tuple[int, ...] = (1, 2, 3, 4, 8)) -> pd.DataFrame:
    frame = pd.DataFrame({"y": series})
    for lag in lags:
        frame[f"lag_{lag}"] = series.shift(lag)
    frame["roll_4"] = series.shift(1).rolling(4).mean()
    frame["roll_8"] = series.shift(1).rolling(8).mean()
    return frame.dropna()
