"""Generate the SYNTHETIC extension tables.

Why this exists
---------------
The Olist dataset has revenue but no cost, no marketing spend and no returns.
Without them, "profit margin", "CAC" and "returns rate" cannot be computed at
all. Rather than leave three sections of the brief empty, this module creates
clearly-labelled simulated tables so the analysis pipeline is complete and the
assumptions are visible.

Every number produced here is synthetic and every output that uses it says so.
Nothing in this file changes the real Olist facts.

Assumptions (also documented in data/data_dictionary/synthetic_extensions.md)
----------------------------------------------------------------------------
* gross margin per category is drawn from a normal distribution around a
  category-typical mean, clipped to a plausible 12%-55% range
* monthly marketing spend is 6%-13% of that month's real revenue, higher in
  November/December, split across five channels with fixed weights
* return probability per order line is 2.1% base, multiplied by 2.2 when the
  delivery was late and 1.8 when the review score was 2 or lower

Everything is seeded, so the same input produces the same output.

    python -m src.ingestion.generate_synthetic
"""
from __future__ import annotations

import random
from datetime import date, timedelta

import pandas as pd

from src.utils import db
from src.utils.config import SYNTHETIC

SEED = 360360

# category -> (mean gross margin, sd)
CATEGORY_MARGIN = {
    "health_beauty": (0.38, 0.06), "watches_gifts": (0.34, 0.07),
    "bed_bath_table": (0.32, 0.06), "sports_leisure": (0.30, 0.06),
    "computers_accessories": (0.22, 0.05), "furniture_decor": (0.33, 0.07),
    "cool_stuff": (0.36, 0.08), "housewares": (0.31, 0.06),
    "auto": (0.26, 0.06), "garden_tools": (0.29, 0.06),
    "toys": (0.35, 0.07), "baby": (0.33, 0.06),
}
DEFAULT_MARGIN = (0.30, 0.07)

CHANNELS = {
    "paid_search": 0.42, "paid_social": 0.26, "marketplace_ads": 0.16,
    "affiliate": 0.10, "email": 0.06,
}
RETURN_REASONS = ["damaged", "not_as_described", "late_delivery", "changed_mind",
                  "wrong_item", "quality"]


def product_costs() -> pd.DataFrame:
    df = db.to_df("""
        SELECT p.product_key, p.category_en,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY i.price) AS median_price
        FROM warehouse.dim_product p
        JOIN warehouse.fact_order_items i ON i.product_key = p.product_key
        GROUP BY 1, 2
    """)
    rng = random.Random(SEED)
    rows = []
    for rec in df.itertuples(index=False):
        mean, sd = CATEGORY_MARGIN.get(rec.category_en, DEFAULT_MARGIN)
        margin = min(0.55, max(0.12, rng.gauss(mean, sd)))
        unit_cost = round(float(rec.median_price) * (1 - margin), 2)
        rows.append((rec.product_key, rec.category_en, round(float(rec.median_price), 2),
                     unit_cost, round(margin, 4)))
    return pd.DataFrame(rows, columns=["product_key", "category_en", "median_price",
                                       "unit_cost", "gross_margin"])


def marketing_spend() -> pd.DataFrame:
    df = db.to_df("""
        SELECT to_char(date_trunc('month', purchase_ts), 'YYYY-MM') AS ym,
               date_trunc('month', purchase_ts)::date AS month,
               sum(product_revenue) AS revenue
        FROM warehouse.fact_orders
        WHERE purchase_ts >= TIMESTAMP '2017-01-01' AND purchase_ts < TIMESTAMP '2018-09-01'
        GROUP BY 1, 2 ORDER BY 2
    """)
    rng = random.Random(SEED + 1)
    rows = []
    for rec in df.itertuples(index=False):
        month = rec.month
        ratio = rng.uniform(0.06, 0.10)
        if month.month in (11, 12):
            ratio += 0.03
        total = float(rec.revenue) * ratio
        for channel, weight in CHANNELS.items():
            spend = round(total * weight * rng.uniform(0.9, 1.1), 2)
            cpm = rng.uniform(6, 14)
            impressions = int(spend / cpm * 1000)
            ctr = rng.uniform(0.008, 0.031)
            rows.append((month, channel, spend, impressions,
                         int(impressions * ctr), round(rng.uniform(1.4, 3.9), 2)))
    return pd.DataFrame(rows, columns=["month", "channel", "spend", "impressions",
                                       "clicks", "avg_cpc"])


def returns() -> pd.DataFrame:
    df = db.to_df("""
        SELECT i.order_id, i.order_item_id, i.product_key, i.price,
               coalesce(i.is_late, false) AS is_late, i.review_score,
               i.date_key
        FROM warehouse.fact_order_items i
        WHERE i.date_key >= DATE '2017-01-01' AND i.date_key < DATE '2018-09-01'
    """)
    rng = random.Random(SEED + 2)
    rows = []
    rid = 0
    for rec in df.itertuples(index=False):
        p = 0.021
        if rec.is_late:
            p *= 2.2
        if rec.review_score is not None and rec.review_score <= 2:
            p *= 1.8
        if rng.random() > p:
            continue
        rid += 1
        reason = "late_delivery" if rec.is_late else rng.choice(RETURN_REASONS)
        return_date = rec.date_key + timedelta(days=rng.randint(3, 30))
        rows.append((f"RET{rid:07d}", rec.order_id, rec.order_item_id, rec.product_key,
                     return_date, reason, round(float(rec.price), 2),
                     rng.choice(["refunded", "refunded", "refunded", "in_review"])))
    return pd.DataFrame(rows, columns=["return_id", "order_id", "order_item_id",
                                       "product_key", "return_date", "reason",
                                       "refund_amount", "status"])


def main() -> None:
    SYNTHETIC.mkdir(parents=True, exist_ok=True)
    for name, frame in [("dim_product_cost", product_costs()),
                        ("fact_marketing_spend", marketing_spend()),
                        ("fact_returns", returns())]:
        path = SYNTHETIC / f"{name}.csv"
        frame.to_csv(path, index=False)
        print(f"wrote {path.name:<28} {len(frame):>8,} rows")


if __name__ == "__main__":
    main()
