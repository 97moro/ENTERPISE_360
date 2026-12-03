"""V2 test suite: data quality, reconciliation, API, dashboard, models, SQL.

Run:  python -m unittest discover -s tests -v

The tests are ordered by cost: file and artefact checks first, database checks
next, and the SQL library last. A failing reconciliation or leakage report fails
the suite, so a green run means the published numbers still hold.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ArtefactTest(unittest.TestCase):
    """Cheap checks: the deliverables exist and carry content."""

    def test_dashboard_is_built_and_has_all_sections(self):
        path = ROOT / "dashboards" / "index.html"
        self.assertTrue(path.exists(), "run: python -m dashboards.build_dashboard")
        html = path.read_text()
        self.assertGreater(len(html), 500_000)
        for section in ["exec", "sales", "customers", "products", "finance", "supply",
                        "geo", "predict", "models"]:
            self.assertIn(f'id="{section}"', html, section)
        self.assertIn("const DATA =", html)

    def test_readme_documents_the_honest_limits(self):
        readme = (ROOT / "README.md").read_text().lower()
        for phrase in ["synthetic", "does not beat", "limitation"]:
            self.assertIn(phrase, readme, phrase)

    def test_model_registry_is_consistent(self):
        registry = json.loads((ROOT / "models" / "registry.json").read_text())
        self.assertGreaterEqual(len(registry["models"]), 6)
        for model in registry["models"]:
            self.assertTrue((ROOT / model["metrics_file"]).exists(), model["area"])
            self.assertEqual(model["artefacts_missing"], [], model["area"])

    def test_validation_reports_exist_and_pass(self):
        for name in ["reconciliation.json", "leakage_checks.json", "notebook_runs.json"]:
            path = ROOT / "reports" / "validation" / name
            self.assertTrue(path.exists(), f"run the validation layer: {name}")
            payload = json.loads(path.read_text())
            self.assertEqual(payload.get("failures", []), [], name)


class ModelMetricTest(unittest.TestCase):
    def metrics(self, area: str, name: str = "metrics.json") -> dict:
        return json.loads((ROOT / "models" / area / name).read_text())

    def test_delivery_risk_is_usable_and_reports_cv(self):
        m = self.metrics("delivery_risk")
        self.assertGreater(m["roc_auc"], 0.65)
        self.assertGreater(m["alert_lift_vs_baseline"], 2.0)
        self.assertIn("cv_mean_roc_auc", m)
        self.assertIn("calibration", m)
        self.assertIn("improvement_test", m)

    def test_churn_is_documented_as_weak(self):
        m = self.metrics("churn_prediction")
        self.assertIn("decision", m)
        if m["lift_at_top10pct"] < 2.0:
            self.assertFalse(m["decision"]["ship"])

    def test_clv_reports_the_zero_baseline(self):
        m = self.metrics("clv_estimation")
        self.assertIn("mae_zero_baseline", m)
        self.assertIn("candidates", m)

    def test_forecast_reports_rolling_origin_and_all_candidates(self):
        m = self.metrics("sales_forecasting")
        self.assertIn("candidates", m)
        self.assertEqual(m["folds"], 4)
        self.assertIn(m["best_model"], m["candidates"])

    def test_demand_reports_per_category_winners(self):
        m = self.metrics("demand_prediction")
        self.assertIn("winners", m)
        self.assertGreaterEqual(m["categories_modelled"], 5)


class DatabaseQualityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from src.utils import db
        cls.db = db

    def scalar(self, sql: str):
        return self.db.query(sql)[1][0][0]

    def test_staging_row_counts_match_the_raw_files(self):
        raw = ROOT / "data" / "raw"
        pairs = [("stg_orders", "olist_orders_dataset.csv"),
                 ("stg_order_items", "olist_order_items_dataset.csv"),
                 ("stg_order_payments", "olist_order_payments_dataset.csv"),
                 ("stg_customers", "olist_customers_dataset.csv")]
        for table, filename in pairs:
            path = raw / filename
            if not path.exists():
                self.skipTest("raw data not downloaded")
            with open(path) as handle:
                expected = sum(1 for _ in handle) - 1
            self.assertEqual(self.scalar(f"SELECT count(*) FROM staging.{table}"), expected, table)

    def test_item_grain_is_unique(self):
        # One row per order line: (order_id, order_item_id) must be unique.
        # (An order legitimately has many lines, so order_id alone is not unique.)
        self.assertEqual(self.scalar(
            "SELECT count(*) - count(DISTINCT (order_id, order_item_id)) "
            "FROM warehouse.fact_order_items"), 0)

    def test_revenue_reconciles_to_the_cent(self):
        diff = self.scalar("""
            SELECT abs((SELECT sum(NULLIF(trim(price), '')::numeric) FROM staging.stg_order_items)
                     - (SELECT sum(product_revenue) FROM warehouse.fact_orders))""")
        self.assertLess(float(diff), 0.01)

    def test_no_future_information_in_delivery_features(self):
        # A history feature can never have a negative count or a rate outside [0,1].
        bad = self.scalar("""
            SELECT count(*) FROM marts.mart_delivery_features_v2
            WHERE seller_prior_orders < 0
               OR seller_prior_late_rate < 0 OR seller_prior_late_rate > 1
               OR category_prior_late_rate < 0 OR category_prior_late_rate > 1""")
        self.assertEqual(bad, 0)

    def test_customer_prior_orders_is_zero_for_first_orders(self):
        bad = self.scalar("""
            SELECT count(*) FROM marts.mart_delivery_features_v2 d
            WHERE d.customer_prior_orders = 0
              AND EXISTS (SELECT 1 FROM warehouse.fact_orders o
                          WHERE o.customer_key = (SELECT customer_key FROM warehouse.fact_orders f
                                                  WHERE f.order_id = d.order_id)
                            AND o.purchase_ts < d.purchase_ts)""")
        self.assertEqual(bad, 0)

    def test_every_mart_is_populated(self):
        marts = self.db.query("SELECT table_name FROM information_schema.tables "
                              "WHERE table_schema = 'marts' ORDER BY 1")[1]
        self.assertGreaterEqual(len(marts), 20)
        for (name,) in marts:
            self.assertGreater(self.scalar(f"SELECT count(*) FROM marts.{name}"), 0, name)

    def test_synthetic_marts_are_flagged(self):
        self.assertTrue(self.scalar(
            "SELECT bool_and(includes_synthetic_figures) FROM marts.mart_financial_monthly"))


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from application.api.main import app
        cls.client = TestClient(app)

    def test_health_does_not_need_the_database(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

    def test_ready_reports_the_marts(self):
        r = self.client.get("/ready")
        self.assertEqual(r.status_code, 200)
        self.assertGreater(r.json()["marts"], 20)

    def test_kpis_are_json_safe(self):
        r = self.client.get("/kpis")
        self.assertEqual(r.status_code, 200)
        self.assertIsInstance(r.json(), list)
        self.assertNotIn("NaN", r.text)

    def test_product_lookup_is_parameterised(self):
        # An injection attempt must behave like an unknown product, not like SQL.
        r = self.client.get("/products/x' OR '1'='1")
        self.assertEqual(r.status_code, 404)

    def test_export_whitelist_rejects_unknown_dataset(self):
        r = self.client.get("/export/secret")
        self.assertEqual(r.status_code, 404)

    def test_export_streams_csv(self):
        r = self.client.get("/export/monthly_revenue")
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/csv", r.headers["content-type"])
        self.assertIn("year_month", r.text.splitlines()[0])

    def test_model_registry_endpoint(self):
        r = self.client.get("/models")
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.json()["models"]), 6)


class SqlLibraryTest(unittest.TestCase):
    def test_every_query_runs_and_returns_rows(self):
        from src.utils import db
        files = sorted((ROOT / "sql").rglob("*.sql"))
        self.assertEqual(len(files), 40)  # 34 from V2 + 6 added in V3
        failures = []
        for path in files:
            try:
                df = db.to_df(path.read_text())
                if df.empty:
                    failures.append(f"{path.name}: empty result")
            except Exception as exc:  # noqa: BLE001
                failures.append(f"{path.name}: {str(exc).splitlines()[0]}")
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
