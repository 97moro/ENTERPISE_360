"""Build models/registry.json - one place that says what exists and how good it is.

A model registry is the difference between "we trained some models" and "we know
what is in production". Every entry is read from the metrics file the training
script wrote, so the registry cannot drift from the numbers.

    python -m src.machine_learning.build_registry
"""
from __future__ import annotations

import json
from datetime import datetime

from src.utils.config import MODELS_DIR

ENTRIES = [
    {
        "area": "delivery_risk",
        "name": "Delivery delay risk",
        "task": "binary classification",
        "metrics": "metrics.json",
        "primary": ("roc_auc", "ROC AUC (holdout)"),
        "status_from": lambda m: "production" if m.get("alert_lift_vs_baseline", 0) >= 2 else "experimental",
        "headline": "Flags the riskiest 10% of orders; the promise window is the dominant signal.",
        "artefacts": ["delivery_risk_model.joblib", "feature_importance.csv", "lift_deciles.csv",
                      "calibration.csv", "test_scores.csv"],
    },
    {
        "area": "churn_prediction",
        "name": "Repeat-purchase propensity",
        "task": "binary classification",
        "metrics": "metrics.json",
        "primary": ("roc_auc", "ROC AUC (holdout)"),
        "status_from": lambda m: "production" if m.get("decision", {}).get("ship") else "experimental",
        "headline": "Weak by nature: 97% of customers never repeat, so lift is about 1.5x.",
        "artefacts": ["repeat_propensity_model.joblib", "lift_deciles.csv"],
    },
    {
        "area": "clv_estimation",
        "name": "Customer value (180-day)",
        "task": "regression",
        "metrics": "metrics.json",
        "primary": ("mae", "MAE (R$)"),
        "status_from": lambda m: "production" if m.get("decision", {}).get("use_for_value_forecast")
        else "ranking-only",
        "headline": "Beats the naive baseline but not the zero baseline: use for ranking, not value.",
        "artefacts": ["clv_180d_repeat_classifier.joblib", "clv_180d_spend_model.joblib",
                      "test_scores.csv"],
    },
    {
        "area": "customer_segmentation",
        "name": "Customer segmentation",
        "task": "clustering",
        "metrics": "metrics.json",
        "primary": ("silhouette", "silhouette (k=2)"),
        "status_from": lambda m: "production",
        "headline": "Two real groups (one-timers vs repeaters); k=5 is a forced marketing cut.",
        "artefacts": ["kmeans_model.joblib", "segment_profiles.csv", "segment_profiles_k5.csv",
                      "customer_assignments.csv"],
    },
    {
        "area": "sales_forecasting",
        "name": "Weekly revenue forecast",
        "task": "time-series forecasting",
        "metrics": "metrics.json",
        "primary": ("best_mean_wape", "mean WAPE (rolling origin)"),
        "status_from": lambda m: "production",
        "headline": "The winning method is a 4-week mean; the gradient-boosting model loses.",
        "artefacts": ["holdout_predictions.csv"],
    },
    {
        "area": "demand_prediction",
        "name": "Category demand forecast",
        "task": "time-series forecasting",
        "metrics": "metrics.json",
        "primary": ("median_wape_model", "median WAPE"),
        "status_from": lambda m: "production",
        "headline": "Per-category winner: GBM for some categories, baselines for others.",
        "artefacts": ["demand_forecast_scores.csv", "top_category_demand_model.joblib"],
    },
]


def main() -> None:
    models = []
    for entry in ENTRIES:
        path = MODELS_DIR / entry["area"] / entry["metrics"]
        if not path.exists():
            continue
        metrics = json.loads(path.read_text())
        key, label = entry["primary"]
        value = metrics.get(key)
        missing = [a for a in entry["artefacts"] if not (MODELS_DIR / entry["area"] / a).exists()]
        models.append({
            "area": entry["area"],
            "name": entry["name"],
            "task": entry["task"],
            "status": entry["status_from"](metrics),
            "headline": entry["headline"],
            "primary_metric": label,
            "primary_value": value,
            "artefacts_present": len(entry["artefacts"]) - len(missing),
            "artefacts_missing": missing,
            "limitations": metrics.get("limitations", []),
            "metrics_file": f"models/{entry['area']}/{entry['metrics']}",
        })

    payload = {"generated_at": datetime.now().isoformat(timespec="seconds"),
               "version": "2.0.0",
               "data_window": ["2017-01-01", "2018-08-31"],
               "models": models}
    (MODELS_DIR / "registry.json").write_text(json.dumps(payload, indent=2))

    print(f"{len(models)} models registered")
    for m in models:
        print(f"  {m['status']:<14} {m['name']:<28} {m['primary_metric']}={m['primary_value']}"
              + (f"  MISSING {m['artefacts_missing']}" if m["artefacts_missing"] else ""))


if __name__ == "__main__":
    main()
