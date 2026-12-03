"""Database integrity tests: grain, reconciliation, referential rules.

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import unittest

from src.utils import db


class DatabaseTest(unittest.TestCase):
    def scalar(self, sql):
        return db.query(sql)[1][0][0]

    def test_fact_orders_grain(self):
        self.assertEqual(self.scalar("SELECT count(*) - count(DISTINCT order_id) FROM warehouse.fact_orders"), 0)

    def test_every_raw_order_present(self):
        self.assertEqual(self.scalar("""
            SELECT (SELECT count(*) FROM staging.stg_orders)
                 - (SELECT count(*) FROM warehouse.fact_orders)"""), 0)

    def test_item_revenue_reconciles(self):
        diff = self.scalar("""
            SELECT abs((SELECT sum(NULLIF(trim(price), '')::numeric) FROM staging.stg_order_items)
                     - (SELECT sum(product_revenue) FROM warehouse.fact_orders))""")
        self.assertLess(float(diff), 0.01)

    def test_payments_reconcile(self):
        diff = self.scalar("""
            SELECT abs((SELECT sum(NULLIF(trim(payment_value), '')::numeric) FROM staging.stg_order_payments)
                     - (SELECT sum(payment_total) FROM warehouse.fact_orders))""")
        self.assertLess(float(diff), 0.01)

    def test_no_delivery_before_purchase(self):
        self.assertEqual(self.scalar(
            "SELECT count(*) FROM warehouse.fact_orders WHERE delivered_ts < purchase_ts"), 0)

    def test_geolocation_unique_per_zip(self):
        self.assertEqual(self.scalar(
            "SELECT count(*) - count(DISTINCT zip_prefix) FROM warehouse.dim_geo"), 0)

    def test_customer_dimension_unique(self):
        self.assertEqual(self.scalar(
            "SELECT count(*) - count(DISTINCT customer_key) FROM warehouse.dim_customer"), 0)

    def test_review_scores_in_range(self):
        self.assertEqual(self.scalar("""
            SELECT count(*) FROM warehouse.fact_orders
            WHERE review_score IS NOT NULL AND (review_score < 1 OR review_score > 5)"""), 0)

    def test_marts_populated(self):
        for table in ["mart_executive_kpis", "mart_monthly_revenue", "mart_category_performance",
                      "mart_customer_rfm", "mart_state_performance", "mart_financial_monthly"]:
            self.assertGreater(self.scalar(f"SELECT count(*) FROM marts.{table}"), 0, table)

    def test_synthetic_tables_flagged(self):
        self.assertTrue(self.scalar(
            "SELECT bool_and(includes_synthetic_figures) FROM marts.mart_financial_monthly"))


if __name__ == "__main__":
    unittest.main()
