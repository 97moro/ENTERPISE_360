"""Tests for the V3 integration: Project A's synthetic tables and the marts,
queries and Power BI project built on them.

Every assertion here is a fact this build environment can check. Anything the
environment cannot check (opening the PBIP in Power BI Desktop) is asserted
only as a structural property and is called out as untested in
docs/v3/V3_VALIDATION_REPORT.md.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import pandas as pd

from src.utils import db

ROOT = Path(__file__).resolve().parents[1]
POWERBI = ROOT / "data" / "processed" / "powerbi"
PBIP = ROOT / "powerbi" / "ENTERPRISE_360_V3"


class ImportedSyntheticTablesTest(unittest.TestCase):
    def test_row_counts_match_project_a(self):
        expected = {
            "warehouse.fact_inventory_monthly": 374_782,
            "warehouse.fact_finance_ledger": 483_015,
            "warehouse.dim_carrier_sla": 216,
            "warehouse.dim_warehouse": 6,
        }
        for table, rows in expected.items():
            with self.subTest(table=table):
                _, result = db.query(f"SELECT count(*) FROM {table}")
                self.assertEqual(result[0][0], rows)

    def test_every_synthetic_table_is_registered(self):
        df = db.to_df("SELECT * FROM warehouse.synthetic_data_register")
        self.assertEqual(len(df), 7)
        self.assertFalse(df["row_count"].isna().any())
        self.assertTrue((df["row_count"] > 0).all())

    def test_inventory_joins_to_real_products(self):
        _, rows = db.query("""
            SELECT count(*) FROM warehouse.fact_inventory_monthly inv
            JOIN warehouse.dim_product p ON p.product_key = inv.product_key""")
        _, total = db.query("SELECT count(*) FROM warehouse.fact_inventory_monthly")
        self.assertEqual(rows[0][0], total[0][0])

    def test_ledger_joins_to_real_orders(self):
        _, rows = db.query("""
            SELECT count(*) FROM warehouse.fact_finance_ledger l
            JOIN warehouse.fact_orders o ON o.order_id = l.order_id""")
        _, total = db.query("SELECT count(*) FROM warehouse.fact_finance_ledger")
        self.assertEqual(rows[0][0], total[0][0])

    def test_ledger_revenue_reconciles_to_delivered_orders(self):
        df = db.to_df("""
            SELECT (SELECT round(sum(amount_brl), 2) FROM warehouse.fact_finance_ledger
                     WHERE entry_type = 'revenue') AS ledger,
                   (SELECT round(sum(product_revenue), 2) FROM warehouse.fact_orders
                     WHERE delivered_ts IS NOT NULL) AS delivered""")
        gap = float(df["ledger"][0]) - float(df["delivered"][0])
        self.assertGreater(gap, 0)
        self.assertLess(gap, 1_000)


class FinancialPnlTest(unittest.TestCase):
    def test_operating_profit_is_the_ledger_sum(self):
        df = db.to_df("SELECT * FROM marts.mart_financial_pnl")
        recomputed = (df["revenue"] - df["cogs"] - df["shipping_cost"]
                      - df["marketplace_fee"] - df["tax"] - df["refunds"])
        self.assertLess((recomputed - df["operating_profit"]).abs().max(), 0.02)

    def test_every_pnl_row_is_flagged_synthetic(self):
        df = db.to_df("SELECT DISTINCT includes_synthetic_figures FROM marts.mart_financial_pnl")
        self.assertEqual(len(df), 1)
        self.assertTrue(bool(df.iloc[0, 0]))

    def test_hub_opex_is_a_memo_not_a_subtraction(self):
        df = db.to_df("SELECT * FROM marts.mart_financial_pnl")
        self.assertTrue((df["warehouse_opex_monthly_synthetic"] > 0).all())
        self.assertLess((df["revenue"] - df["cogs"] - df["shipping_cost"] - df["marketplace_fee"]
                         - df["tax"] - df["refunds"] - df["operating_profit"]).abs().max(), 0.02)


class MetricBridgeTest(unittest.TestCase):
    def test_bridge_reproduces_both_projects(self):
        df = db.to_df("SELECT metric, value FROM marts.mart_metric_bridge")
        values = dict(zip(df["metric"], df["value"]))
        self.assertAlmostEqual(values["product revenue, V2 analysis window"], 13_541_712.78, places=2)
        self.assertAlmostEqual(values["GMV incl freight, V2 analysis window"], 15_786_203.57, places=2)
        self.assertAlmostEqual(values["Project A GMV (delivered + shipped, price only)"],
                               13_372_225.55, places=2)
        self.assertAlmostEqual(values["Project A product revenue (delivered only, ledger)"],
                               13_221_498.11, places=2)


class IntelligenceMartsTest(unittest.TestCase):
    def test_inventory_mart_covers_every_month_and_category(self):
        df = db.to_df("SELECT count(*) rows, count(DISTINCT month) months, "
                      "count(DISTINCT category_en) categories FROM marts.mart_inventory_health")
        self.assertEqual(int(df["months"][0]), 26)
        self.assertGreater(int(df["categories"][0]), 60)
        self.assertGreater(int(df["rows"][0]), 1_000)

    def test_carrier_mart_is_complete(self):
        df = db.to_df("SELECT * FROM marts.mart_carrier_performance")
        self.assertEqual(len(df), 216)
        self.assertTrue(df["status"].isin(["meets target", "below target", "no orders"]).all())

    def test_data_quality_mart_reports_every_check(self):
        df = db.to_df("SELECT * FROM marts.mart_data_quality")
        self.assertEqual(len(df), 16)
        self.assertTrue(df["status"].isin(["pass", "review"]).all())
        review = df[df["status"] == "review"]["check_name"].tolist()
        self.assertTrue(any("Refund entries without an amount" in r for r in review))


class PowerBiProjectTest(unittest.TestCase):
    def test_pbip_structure_exists(self):
        self.assertTrue((PBIP / "ENTERPRISE_360_V3.pbip").exists())
        model = PBIP / "ENTERPRISE_360_V3.SemanticModel" / "definition"
        self.assertTrue((model / "model.tmdl").exists())
        self.assertTrue((model / "relationships.tmdl").exists())
        tables = list((model / "tables").glob("*.tmdl"))
        self.assertGreaterEqual(len(tables), 25)
        self.assertTrue((PBIP / "ENTERPRISE_360_V3.Report" / "report.json").exists())

    def test_report_has_eight_pages_and_valid_references(self):
        report = json.loads((PBIP / "ENTERPRISE_360_V3.Report" / "report.json").read_text())
        self.assertEqual(len(report["sections"]), 8)
        measures = set()
        for path in (PBIP / "ENTERPRISE_360_V3.SemanticModel" / "definition" / "tables").glob("*.tmdl"):
            for line in path.read_text().splitlines():
                if line.strip().startswith("measure '"):
                    measures.add(line.strip().split("'")[1])
        problems = []
        for section in report["sections"]:
            for container in section["visualContainers"]:
                cfg = json.loads(container["config"])
                for select in cfg["singleVisual"]["prototypeQuery"]["Select"]:
                    entity, prop = select["Name"].split(".", 1)
                    csv = POWERBI / f"{entity}.csv"
                    if not csv.exists():
                        problems.append(f"{entity}: table not exported")
                        continue
                    if prop not in pd.read_csv(csv, nrows=0).columns and prop not in measures:
                        problems.append(f"{entity}.{prop}: neither column nor measure")
        self.assertEqual(problems, [])

    def test_measures_documented_in_the_dax_file(self):
        dax = (ROOT / "powerbi" / "dax" / "measures.dax").read_text()
        self.assertIn("Product Revenue", dax)
        self.assertIn("Gross Margin", dax)


if __name__ == "__main__":
    unittest.main()
