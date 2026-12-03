"""Export the standard chart set as PNGs for the reports and the README.

Reads the exported query results in data/processed/query_results/, so it runs
without a database connection. Regenerate them first with
`python3 -m src.analytics.run_sql_library`.
"""
from __future__ import annotations

import json
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]
QR = ROOT / "data" / "processed" / "query_results"
OUT = ROOT / "reports" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({"figure.dpi": 130, "font.size": 9, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.25})
NAVY, TEAL, AMBER, RED = "#1f3a5f", "#2a9d8f", "#e9c46a", "#c1440e"


def save(fig, name):
    path = OUT / name
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {path.relative_to(ROOT)}")


def read(name):
    path = QR / name
    if not path.exists():
        print(f"skip (missing): {name}")
        return None
    return pd.read_csv(path)


def col(df, *hints, exclude=()):
    for hint in hints:
        for c in df.columns:
            if hint in c.lower() and c not in exclude:
                return c
    return df.columns[0]


def bar(df, x, y, title, name, color=NAVY, horizontal=False, fmt="{:,.0f}", xlabel=None):
    fig, ax = plt.subplots(figsize=(7, 4))
    if horizontal:
        ax.barh(df[x][::-1], df[y][::-1], color=color)
        ax.bar_label(ax.containers[0], fmt=fmt, fontsize=7, padding=2)
    else:
        ax.bar(df[x], df[y], color=color)
        ax.bar_label(ax.containers[0], fmt=fmt, fontsize=7, padding=2)
        ax.tick_params(axis="x", rotation=45)
    ax.set_title(title, loc="left", fontweight="bold")
    ax.set_xlabel(xlabel or y.replace("_", " "))
    save(fig, name)


def main():
    monthly = read("sales__01_monthly_revenue.csv")
    if monthly is not None:
        d, r = col(monthly, "month"), col(monthly, "revenue")
        fig, ax = plt.subplots(figsize=(8, 3.6))
        ax.plot(pd.to_datetime(monthly[d]), monthly[r], color=NAVY, lw=2, marker="o", ms=3)
        ax.set_title("Monthly product revenue (real Olist transactions)", loc="left", fontweight="bold")
        ax.set_ylabel("R$")
        save(fig, "01_monthly_revenue.png")

    states = read("logistics__03_state_performance.csv")
    if states is not None:
        s, r = col(states, "state"), col(states, "revenue")
        bar(states.nlargest(10, r), s, r, "Top 10 states by revenue", "02_revenue_by_state.png", horizontal=True)

    cats = read("products__01_category_performance.csv")
    if cats is not None:
        c, r = col(cats, "category"), col(cats, "revenue")
        bar(cats.nlargest(12, r), c, r, "Revenue by category (top 12)", "03_revenue_by_category.png", TEAL, horizontal=True)

    if states is not None:
        s = col(states, "state")
        rate = col(states, "late")
        bar(states.nlargest(12, rate), s, rate, "Late delivery rate by state (worst 12)",
            "04_late_rate_by_state.png", RED, horizontal=True, fmt="{:.1f}", xlabel="late %")

    cohorts = read("customers__02_cohort_retention.csv")
    if cohorts is not None:
        ch, off, act = col(cohorts, "cohort"), col(cohorts, "offset"), col(cohorts, "retention")
        fig, ax = plt.subplots(figsize=(7, 3.6))
        for _, grp in cohorts.groupby(ch):
            ax.plot(grp[off], grp[act], alpha=0.55, lw=1.2)
        ax.set_title("Cohort retention since first order", loc="left", fontweight="bold")
        ax.set_xlabel("months since first order")
        ax.set_ylabel("retention %")
        save(fig, "05_cohort_retention.png")

    pareto = read("products__02_product_pareto.csv")
    if pareto is not None and len(pareto) > 1:
        rank = col(pareto, "rank", "row")
        cum = col(pareto, "cumulative", "cum")
        fig, ax = plt.subplots(figsize=(7, 3.6))
        ax.plot(pareto[rank], pareto[cum], color=AMBER, lw=2)
        ax.set_title("Cumulative revenue share by product rank (Pareto)", loc="left", fontweight="bold")
        ax.set_xlabel("product rank")
        ax.set_ylabel("cumulative revenue %")
        save(fig, "06_product_pareto.png")

    metrics = ROOT / "models" / "demand_prediction" / "metrics.json"
    if metrics.exists():
        m = json.loads(metrics.read_text())
        rows = m.get("categories") or m.get("per_category") or []
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            df = pd.DataFrame(rows)
            wcol = next((c for c in df.columns if "wape" in c.lower()), None)
            ncol = next((c for c in df.columns if "categ" in c.lower()), None)
            if wcol and ncol:
                df = df.sort_values(wcol)
                fig, ax = plt.subplots(figsize=(7, 4))
                ax.barh(df[ncol], df[wcol], color=TEAL)
                ax.bar_label(ax.containers[0], fmt="{:.0f}", fontsize=7, padding=2)
                ax.set_title("Demand forecast WAPE by category (lower is better)", loc="left", fontweight="bold")
                ax.set_xlabel("WAPE %")
                save(fig, "07_demand_wape_by_category.png")

    print("charts done ->", OUT)


if __name__ == "__main__":
    main()
