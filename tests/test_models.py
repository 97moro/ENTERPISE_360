"""Model sanity tests: artefacts exist and metrics are real numbers."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"


class ModelTest(unittest.TestCase):
    def test_delivery_risk_metrics(self):
        m = json.loads((MODELS / "delivery_risk" / "metrics.json").read_text())
        self.assertGreater(m["roc_auc"], 0.6)
        self.assertGreater(m["alert_recall_pct"], 10)

    def test_clv_metrics_present(self):
        m = json.loads((MODELS / "clv_estimation" / "metrics.json").read_text())
        self.assertIn("mae", m)
        self.assertIn("mae_zero_baseline", m)

    def test_forecasting_reports_baseline(self):
        m = json.loads((MODELS / "sales_forecasting" / "metrics.json").read_text())
        self.assertIn("wape_last_value", m)

    def test_artifacts_exist(self):
        for path in ["delivery_risk/delivery_risk_model.joblib",
                     "churn_prediction/repeat_propensity_model.joblib",
                     "customer_segmentation/kmeans_model.joblib"]:
            self.assertTrue((MODELS / path).exists(), path)


if __name__ == "__main__":
    unittest.main()
