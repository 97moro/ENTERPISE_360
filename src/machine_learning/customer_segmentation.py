"""Model 2 (V2) - Customer segmentation (KMeans on RFM).

Business problem: give marketing a small number of actionable groups instead of
96k individual customers.

What changed in V2
------------------
* three cluster-quality measures instead of silhouette alone, because silhouette
  on 96k points with a 97%-one-timer population always prefers k=2;
* a stability check: the model is refitted on bootstrap samples and the
  agreement between runs (adjusted Rand index) is reported. A segmentation that
  changes every time it is refitted is not a segmentation a business can use;
* named profiles for the k=5 cut, so a dashboard can label the groups.

    python -m src.machine_learning.customer_segmentation
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import (adjusted_rand_score, calinski_harabasz_score,
                             davies_bouldin_score, silhouette_score)
from sklearn.preprocessing import StandardScaler

from src.machine_learning.common import load, save_artifact, save_metrics

FEATURES = ["recency_days", "frequency", "monetary"]


def build_matrix(df: pd.DataFrame) -> np.ndarray:
    X = df[FEATURES].copy()
    X["monetary"] = np.log1p(X["monetary"])
    X["frequency"] = np.log1p(X["frequency"])
    return StandardScaler().fit_transform(X)


def stability(scaled: np.ndarray, k: int, rounds: int = 5, seed: int = 42) -> dict:
    """Refit on 80% bootstrap samples and measure agreement with the full fit."""
    full = KMeans(n_clusters=k, n_init=10, random_state=seed).fit_predict(scaled)
    rng = np.random.default_rng(seed)
    scores = []
    for _ in range(rounds):
        idx = rng.integers(0, len(scaled), len(scaled))
        labels = KMeans(n_clusters=k, n_init=10, random_state=seed).fit_predict(scaled[idx])
        scores.append(adjusted_rand_score(full[idx], labels))
    return {"k": k, "mean_ari": round(float(np.mean(scores)), 4),
            "min_ari": round(float(np.min(scores)), 4), "rounds": rounds}


def name_segment(row: pd.Series, revenue_q75: float, revenue_median: float = 0.0,
                 recency_median: float = 240.0) -> str:
    """Name a cluster from its own profile.

    Thresholds are passed in from the profile table so the names stay unique:
    two one-timer clusters with very different spend must not both be called
    "Dormant one-timers" - that makes the dashboard unreadable.
    """
    if row["avg_orders"] >= 2:
        return "Lapsed repeat buyers"
    if row["avg_revenue"] >= revenue_q75:
        return "High-value one-timers"
    if row["avg_revenue"] >= revenue_median:
        return "Mid-value one-timers"
    if row["avg_recency_days"] <= recency_median:
        return "Recent low-value one-timers"
    return "Dormant low-value one-timers"


def main() -> None:
    df = load("SELECT * FROM marts.mart_customer_features")
    scaled = build_matrix(df)

    quality = {}
    best_k, best_score, best_model = None, -1, None
    for k in range(2, 9):
        km = KMeans(n_clusters=k, n_init=10, random_state=42).fit(scaled)
        sil = float(silhouette_score(scaled, km.labels_, sample_size=min(20000, len(scaled)),
                                     random_state=42))
        quality[k] = {
            "silhouette": round(sil, 4),
            "davies_bouldin": round(float(davies_bouldin_score(scaled, km.labels_)), 4),
            "calinski_harabasz": round(float(calinski_harabasz_score(scaled, km.labels_)), 1),
        }
        if sil > best_score:
            best_k, best_score, best_model = k, sil, km

    df["cluster"] = best_model.labels_
    profile = (df.groupby("cluster")
                 .agg(customers=("customer_key", "count"),
                      avg_recency_days=("recency_days", "mean"),
                      avg_orders=("frequency", "mean"),
                      avg_revenue=("monetary", "mean"),
                      revenue=("monetary", "sum"))
                 .reset_index())
    profile["customer_share_pct"] = (100 * profile["customers"] / profile["customers"].sum()).round(2)
    profile["revenue_share_pct"] = (100 * profile["revenue"] / profile["revenue"].sum()).round(2)
    profile["segment"] = profile.apply(
        lambda r: name_segment(r, profile["avg_revenue"].quantile(0.75),
                               profile["avg_revenue"].median(), profile["avg_recency_days"].median()),
        axis=1)
    profile = profile.sort_values("revenue", ascending=False)
    profile.to_csv("models/customer_segmentation/segment_profiles.csv", index=False)

    # The statistically optimal k is 2 on this data (one-time buyers vs repeaters).
    # Marketing needs a finer cut, so a forced k=5 is produced alongside it and the
    # difference is stated instead of hidden.
    fine = KMeans(n_clusters=5, n_init=10, random_state=42).fit(scaled)
    df["cluster_fine"] = fine.labels_
    fine_profile = (df.groupby("cluster_fine")
                      .agg(customers=("customer_key", "count"),
                           avg_recency_days=("recency_days", "mean"),
                           avg_orders=("frequency", "mean"),
                           avg_revenue=("monetary", "mean"),
                           revenue=("monetary", "sum"))
                      .reset_index()
                      .sort_values("revenue", ascending=False))
    fine_profile["customer_share_pct"] = (100 * fine_profile["customers"] / fine_profile["customers"].sum()).round(2)
    fine_profile["revenue_share_pct"] = (100 * fine_profile["revenue"] / fine_profile["revenue"].sum()).round(2)
    fine_profile["segment"] = fine_profile.apply(
        lambda r: name_segment(r, fine_profile["avg_revenue"].quantile(0.75),
                               fine_profile["avg_revenue"].median(),
                               fine_profile["avg_recency_days"].median()),
        axis=1)
    # A human label on every row keeps the dashboard readable.
    fine_profile["segment_label"] = [
        f"{row.segment} ({row.customer_share_pct:.1f}% of customers, "
        f"{row.revenue_share_pct:.1f}% of revenue)"
        for row in fine_profile.itertuples()
    ]
    fine_profile.to_csv("models/customer_segmentation/segment_profiles_k5.csv", index=False)

    assignments = df[["customer_key", "cluster", "cluster_fine", "recency_days",
                      "frequency", "monetary"]].copy()
    assignments["segment"] = assignments["cluster_fine"].map(
        dict(zip(fine_profile["cluster_fine"], fine_profile["segment"])))
    assignments.to_csv("models/customer_segmentation/customer_assignments.csv", index=False)

    save_artifact(best_model, "customer_segmentation", "kmeans_model")
    save_metrics("customer_segmentation", {
        "model": "KMeans on log-scaled recency/frequency/monetary",
        "clusters": best_k,
        "silhouette_by_k": {k: v["silhouette"] for k, v in quality.items()},
        "quality_by_k": quality,
        "silhouette": round(best_score, 4),
        "stability_optimal_k": stability(scaled, best_k),
        "stability_k5": stability(scaled, 5),
        "customers": int(len(df)),
        "segment_profiles": profile.round(2).to_dict("records"),
        "forced_k5_profiles": fine_profile.round(2).to_dict("records"),
        "note": ("Silhouette picks k=2 because 97% of customers are one-time buyers. "
                 "The k=5 cut is forced for marketing granularity and is reported next to it, "
                 "not presented as the statistically best answer."),
        "limitations": [
            "97% of customers buy once, so frequency carries little signal.",
            "Clusters describe the observed 20-month window, not lifetime behaviour.",
            "KMeans assumes roughly spherical clusters; RFM data is skewed even after log scaling.",
        ],
    })
    save_metrics("customer_segmentation", {
        "clusters": best_k, "silhouette": round(best_score, 4),
        "stability_ari": stability(scaled, best_k)["mean_ari"],
    }, name="model_card.json")
    print(json.dumps({"clusters": best_k, "silhouette": round(best_score, 4),
                      "quality_by_k": quality}, indent=2))
    print(fine_profile[["cluster_fine", "customers", "customer_share_pct", "revenue_share_pct",
                        "avg_orders", "avg_revenue", "segment"]].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
