"""Generate the Power BI project (PBIP) for ENTERPRISE 360 V3.

Why a generator and not a hand-written folder: the model and the report must
stay in step with the exported CSVs. Run this after

    python -m src.visualization.export_powerbi

and it writes:

    powerbi/ENTERPRISE_360_V3/ENTERPRISE_360_V3.pbip
    powerbi/ENTERPRISE_360_V3/ENTERPRISE_360_V3.SemanticModel/   (TMDL model)
    powerbi/ENTERPRISE_360_V3/ENTERPRISE_360_V3.Report/           (8 pages)

HONEST STATUS: this project is generated as text and has NOT been opened in
Power BI Desktop here - there is no Desktop and no Windows in this build
environment. The model definition follows the TMDL format and the report uses
the legacy PBIR report.json layout. Treat the first open as a review step.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CSV_DIR = ROOT / "data" / "processed" / "powerbi"
OUT = ROOT / "powerbi" / "ENTERPRISE_360_V3"
MODEL = "ENTERPRISE_360_V3"

# Tables that go into the model, in dependency order. Everything here is a CSV
# written by src/visualization/export_powerbi.py.
TABLES = [
    "dim_date", "dim_customer", "dim_product", "dim_seller", "dim_geo",
    "fact_orders", "fact_order_items",
    "mart_executive_kpis", "mart_monthly_revenue", "mart_category_performance",
    "mart_customer_rfm", "mart_state_performance", "mart_financial_monthly",
    "mart_cohort_retention", "mart_delivery_performance", "mart_seller_performance",
    "mart_product_performance", "mart_demand_series",
    "mart_financial_pnl", "mart_inventory_health", "mart_carrier_performance",
    "mart_data_quality", "mart_metric_bridge", "dim_warehouse", "dim_carrier_sla",
    "synthetic_data_register", "fact_delivery_risk_scores",
    "mart_customer_value_scores", "fact_sales_forecast_holdout",
]

# name -> (DAX expression, format string, home table)
MEASURES = {
    "Product Revenue": ("SUM ( fact_order_items[price] )", "#,0.00", "fact_orders"),
    "Freight Revenue": ("SUM ( fact_order_items[freight_value] )", "#,0.00", "fact_orders"),
    "GMV": ("[Product Revenue] + [Freight Revenue]", "#,0.00", "fact_orders"),
    "Orders": ("DISTINCTCOUNT ( fact_orders[order_id] )", "#,0", "fact_orders"),
    "Customers": ("DISTINCTCOUNT ( fact_orders[customer_key] )", "#,0", "fact_orders"),
    "Items Sold": ("COUNTROWS ( fact_order_items )", "#,0", "fact_orders"),
    "AOV": ("DIVIDE ( [Product Revenue], [Orders] )", "#,0.00", "fact_orders"),
    "Late Rate %": (
        "DIVIDE ( CALCULATE ( COUNTROWS ( fact_orders ), fact_orders[is_late] = TRUE ), "
        "CALCULATE ( COUNTROWS ( fact_orders ), NOT ISBLANK ( fact_orders[is_late] ) ) )",
        "0.0%", "fact_orders"),
    "Avg Delivery Days": ("AVERAGE ( fact_orders[delivery_days] )", "0.0", "fact_orders"),
    "Avg Review": ("AVERAGE ( fact_orders[review_score] )", "0.00", "fact_orders"),
    "Repeat Rate %": (
        "DIVIDE ( CALCULATE ( DISTINCTCOUNT ( fact_orders[customer_key] ), "
        "FILTER ( VALUES ( fact_orders[customer_key] ), CALCULATE ( COUNTROWS ( fact_orders ) ) > 1 ) ), "
        "[Customers] )", "0.0%", "fact_orders"),
    "Revenue (P&L)": ("SUM ( mart_financial_pnl[revenue] )", "#,0.00", "mart_financial_pnl"),
    "Gross Profit": ("SUM ( mart_financial_pnl[gross_profit] )", "#,0.00", "mart_financial_pnl"),
    "Gross Margin %": ("DIVIDE ( [Gross Profit], [Revenue (P&L)] )", "0.0%", "mart_financial_pnl"),
    "Operating Profit": ("SUM ( mart_financial_pnl[operating_profit] )", "#,0.00", "mart_financial_pnl"),
    "Operating Margin %": ("DIVIDE ( [Operating Profit], [Revenue (P&L)] )", "0.0%", "mart_financial_pnl"),
    "Units on Hand": ("SUM ( mart_inventory_health[units_on_hand] )", "#,0", "mart_inventory_health"),
    "Out of Stock %": (
        "DIVIDE ( SUM ( mart_inventory_health[out_of_stock_rows] ), "
        "SUM ( mart_inventory_health[product_months] ) )", "0.0%", "mart_inventory_health"),
    "Months of Cover": ("AVERAGE ( mart_inventory_health[months_of_cover] )", "0.00", "mart_inventory_health"),
    "Quality Checks": ("COUNTROWS ( mart_data_quality )", "#,0", "mart_data_quality"),
    "Checks Needing Review": (
        "CALCULATE ( COUNTROWS ( mart_data_quality ), mart_data_quality[status] = \"review\" )",
        "#,0", "mart_data_quality"),
    "States Below Target": (
        "CALCULATE ( COUNTROWS ( mart_carrier_performance ), "
        "mart_carrier_performance[status] = \"below target\" )", "#,0", "mart_carrier_performance"),
}

MEASURE_TABLE = "fact_orders"


def tmdl_type(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_integer_dtype(series):
        return "int64"
    if pd.api.types.is_float_dtype(series):
        return "double"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "dateTime"
    return "string"


def m_type(dtype: str) -> str:
    return {"boolean": "type logical", "int64": "Int64.Type", "double": "type number",
            "dateTime": "type datetime", "string": "type text"}[dtype]


def guid() -> str:
    return str(uuid.uuid4())


def read_table(name: str) -> pd.DataFrame:
    return pd.read_csv(CSV_DIR / f"{name}.csv", nrows=500, low_memory=False)


def write_table_tmdl(name: str, df: pd.DataFrame) -> None:
    types = {c: tmdl_type(df[c]) for c in df.columns}
    lines = [f"table {name}", f"\tlineageTag: {guid()}", ""]
    for mname, (expr, fmt, home) in MEASURES.items():
        if home != name:
            continue
        lines += [f"\tmeasure '{mname}' = {expr}", f"\t\tformatString: {fmt}",
                  f"\t\tlineageTag: {guid()}", ""]
    for col, dt in types.items():
        lines += [f"\tcolumn {col}", f"\t\tdataType: {dt}", f"\t\tlineageTag: {guid()}",
                  f"\t\tsummarizeBy: {'sum' if dt in ('int64', 'double') else 'none'}",
                  f"\t\tsourceColumn: {col}", ""]
    transform = ", ".join(f'{{"{c}", {m_type(t)}}}' for c, t in types.items())
    lines += [
        f"\tpartition {name} = m", "\t\tmode: import", "\t\tsource =",
        "\t\t\t\tlet",
        f'\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & "/{name}.csv"), '
        '[Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
        "\t\t\t\t    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
        f"\t\t\t\t    Typed = Table.TransformColumnTypes(Promoted, {{{transform}}})",
        "\t\t\t\tin",
        "\t\t\t\t    Typed", "",
        f"\tannotation PBI_ResultType = Table", "",
    ]
    (OUT / f"{MODEL}.SemanticModel" / "definition" / "tables" / f"{name}.tmdl").write_text(
        "\n".join(lines), encoding="utf-8")


def field(entity: str, prop: str, measure: bool = False) -> dict:
    alias = "m" if measure else "f"
    return {"entity": entity, "prop": prop, "alias": alias, "measure": measure}


def query(fields: list[dict]) -> dict:
    sources = {}
    for f in fields:
        sources.setdefault(f["alias"], f["entity"])
    out = {"Version": 2, "From": [{"Name": a, "Entity": e, "Type": 0} for a, e in sources.items()],
           "Select": []}
    for f in fields:
        ref = {"SourceRef": {"Source": f["alias"]}}
        if f["measure"]:
            out["Select"].append({"Measure": {"Expression": ref, "Property": f["prop"]},
                                  "Name": f"{f['entity']}.{f['prop']}",
                                  "NativeReferenceName": f["prop"]})
        else:
            out["Select"].append({"Column": {"Expression": ref, "Property": f["prop"]},
                                  "Name": f"{f['entity']}.{f['prop']}",
                                  "NativeReferenceName": f["prop"]})
    return out


def visual(vtype: str, fields: list[dict], roles: list[str], box: tuple) -> dict:
    x, y, w, h = box
    refs = [{"queryRef": f"{f['entity']}.{f['prop']}"} for f in fields]
    projections = {r: refs for r in roles} if len(roles) == 1 else {
        roles[i]: [refs[i]] for i in range(len(roles))}
    vid = f"v{guid()[:8]}"
    cfg = {
        "name": vid,
        "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": 0, "width": w, "height": h,
                                            "tabOrder": 0}}],
        "singleVisual": {
            "visualType": vtype,
            "projections": projections,
            "prototypeQuery": query(fields),
            "drillFilterOtherVisuals": True,
        },
    }
    return {"x": x, "y": y, "z": 0, "width": w, "height": h,
            "config": json.dumps(cfg), "filters": "[]"}


def card(measure: str, home: str, box) -> dict:
    return visual("card", [field(home, measure, True)], ["Values"], box)


def chart(vtype: str, cat: tuple, value: tuple, box) -> dict:
    c_ent, c_prop = cat
    v_ent, v_prop, v_meas = value
    return visual(vtype, [field(c_ent, c_prop), field(v_ent, v_prop, v_meas)],
                  ["Category", "Y"], box)


def table(columns: list[tuple], box) -> dict:
    fields = [field(e, p, m) for e, p, m in columns]
    return visual("tableEx", fields, ["Values"], box)


def page(name: str, display: str, visuals: list[dict]) -> dict:
    return {"name": name, "displayName": display, "filters": "[]", "ordinal": 0,
            "visualContainers": visuals, "config": "{}", "displayOption": 1,
            "width": 1280, "height": 720}


def build_pages() -> list[dict]:
    W, H = 1280, 720
    pages = []

    pages.append(page("executive", "1 Executive Command Center", [
        card("Product Revenue", "fact_orders", (24, 24, 300, 110)),
        card("Orders", "fact_orders", (336, 24, 220, 110)),
        card("AOV", "fact_orders", (568, 24, 220, 110)),
        card("Late Rate %", "fact_orders", (800, 24, 220, 110)),
        card("Avg Review", "fact_orders", (1032, 24, 220, 110)),
        chart("lineChart", ("mart_monthly_revenue", "year_month"),
              ("mart_monthly_revenue", "revenue", False), (24, 150, 760, 300)),
        chart("clusteredBarChart", ("mart_category_performance", "category_en"),
              ("mart_category_performance", "revenue", False), (800, 150, 452, 300)),
        table([("mart_state_performance", "state", False),
               ("mart_state_performance", "revenue", False),
               ("mart_state_performance", "orders", False),
               ("mart_state_performance", "late_rate_pct", False),
               ("mart_state_performance", "avg_review_score", False)], (24, 466, 1228, 230)),
    ]))

    pages.append(page("financial", "2 Financial Intelligence", [
        card("Revenue (P&L)", "mart_financial_pnl", (24, 24, 280, 110)),
        card("Gross Profit", "mart_financial_pnl", (316, 24, 280, 110)),
        card("Gross Margin %", "mart_financial_pnl", (608, 24, 280, 110)),
        card("Operating Margin %", "mart_financial_pnl", (900, 24, 352, 110)),
        chart("lineChart", ("mart_financial_pnl", "year_month"),
              ("mart_financial_pnl", "revenue", False), (24, 150, 600, 300)),
        chart("clusteredColumnChart", ("mart_financial_pnl", "year_month"),
              ("mart_financial_pnl", "gross_profit", False), (640, 150, 612, 300)),
        table([("mart_financial_pnl", "year_month", False),
               ("mart_financial_pnl", "revenue", False),
               ("mart_financial_pnl", "cogs", False),
               ("mart_financial_pnl", "shipping_cost", False),
               ("mart_financial_pnl", "marketplace_fee", False),
               ("mart_financial_pnl", "tax", False),
               ("mart_financial_pnl", "operating_profit", False)], (24, 466, 1228, 230)),
    ]))

    pages.append(page("inventory", "3 Inventory Intelligence", [
        card("Units on Hand", "mart_inventory_health", (24, 24, 300, 110)),
        card("Out of Stock %", "mart_inventory_health", (336, 24, 300, 110)),
        card("Months of Cover", "mart_inventory_health", (648, 24, 300, 110)),
        chart("clusteredBarChart", ("mart_inventory_health", "category_en"),
              ("mart_inventory_health", "units_on_hand", False), (24, 150, 600, 300)),
        chart("clusteredColumnChart", ("mart_inventory_health", "year_month"),
              ("mart_inventory_health", "out_of_stock_rows", False), (640, 150, 612, 300)),
        table([("mart_inventory_health", "year_month", False),
               ("mart_inventory_health", "category_en", False),
               ("mart_inventory_health", "units_on_hand", False),
               ("mart_inventory_health", "units_sold", False),
               ("mart_inventory_health", "months_of_cover", False),
               ("mart_inventory_health", "out_of_stock_pct", False)], (24, 466, 1228, 230)),
    ]))

    pages.append(page("customer", "4 Customer Intelligence", [
        card("Customers", "fact_orders", (24, 24, 300, 110)),
        card("Repeat Rate %", "fact_orders", (336, 24, 300, 110)),
        chart("clusteredBarChart", ("mart_customer_rfm", "segment"),
              ("mart_customer_rfm", "monetary", False), (24, 150, 600, 300)),
        chart("lineChart", ("mart_cohort_retention", "cohort"),
              ("mart_cohort_retention", "retention_pct", False), (640, 150, 612, 300)),
        table([("mart_customer_rfm", "segment", False),
               ("mart_customer_rfm", "frequency", False),
               ("mart_customer_rfm", "monetary", False),
               ("mart_customer_rfm", "avg_order_value", False)], (24, 466, 1228, 230)),
    ]))

    pages.append(page("sales", "5 Sales Analytics", [
        card("GMV", "fact_orders", (24, 24, 300, 110)),
        card("Items Sold", "fact_orders", (336, 24, 300, 110)),
        chart("lineChart", ("mart_demand_series", "week_start"),
              ("mart_demand_series", "revenue", False), (24, 150, 1228, 300)),
        table([("mart_product_performance", "product_key", False),
               ("mart_product_performance", "category_en", False),
               ("mart_product_performance", "revenue", False),
               ("mart_product_performance", "units_sold", False),
               ("mart_product_performance", "revenue_rank", False)], (24, 466, 1228, 230)),
    ]))

    pages.append(page("supply", "6 Supply Chain Analytics", [
        card("Late Rate %", "fact_orders", (24, 24, 300, 110)),
        card("Avg Delivery Days", "fact_orders", (336, 24, 300, 110)),
        card("States Below Target", "mart_carrier_performance", (648, 24, 300, 110)),
        chart("clusteredColumnChart", ("mart_delivery_performance", "year_month"),
              ("mart_delivery_performance", "on_time_pct", False), (24, 150, 600, 300)),
        chart("clusteredBarChart", ("mart_carrier_performance", "carrier_name"),
              ("mart_carrier_performance", "on_time_pct", False), (640, 150, 612, 300)),
        table([("mart_carrier_performance", "carrier_name", False),
               ("mart_carrier_performance", "destination_state", False),
               ("mart_carrier_performance", "on_time_target_pct", False),
               ("mart_carrier_performance", "on_time_pct", False),
               ("mart_carrier_performance", "status", False)], (24, 466, 1228, 230)),
    ]))

    pages.append(page("predictive", "7 Predictive Intelligence", [
        card("Orders", "fact_orders", (24, 24, 300, 110)),
        chart("clusteredColumnChart", ("fact_delivery_risk_scores", "promise_bucket"),
              ("fact_delivery_risk_scores", "proba", False), (24, 150, 600, 300)),
        chart("clusteredColumnChart", ("fact_delivery_risk_scores", "customer_state"),
              ("fact_delivery_risk_scores", "flagged", False), (640, 150, 612, 300)),
        table([("fact_delivery_risk_scores", "order_id", False),
               ("fact_delivery_risk_scores", "customer_state", False),
               ("fact_delivery_risk_scores", "promised_days", False),
               ("fact_delivery_risk_scores", "proba", False),
               ("fact_delivery_risk_scores", "actual", False),
               ("fact_delivery_risk_scores", "flagged", False)], (24, 466, 1228, 230)),
    ]))

    pages.append(page("quality", "8 Data Quality Center", [
        card("Quality Checks", "mart_data_quality", (24, 24, 300, 110)),
        card("Checks Needing Review", "mart_data_quality", (336, 24, 300, 110)),
        table([("mart_data_quality", "area", False),
               ("mart_data_quality", "check_name", False),
               ("mart_data_quality", "metric_value", False),
               ("mart_data_quality", "expected_value", False),
               ("mart_data_quality", "difference", False),
               ("mart_data_quality", "status", False)], (24, 150, 1228, 300)),
        table([("mart_metric_bridge", "metric", False),
               ("mart_metric_bridge", "definition", False),
               ("mart_metric_bridge", "window", False),
               ("mart_metric_bridge", "value", False)], (24, 466, 1228, 230)),
    ]))

    for i, p in enumerate(pages):
        p["ordinal"] = i
    return pages


def main() -> None:
    model_dir = OUT / f"{MODEL}.SemanticModel"
    report_dir = OUT / f"{MODEL}.Report"
    (model_dir / "definition" / "tables").mkdir(parents=True, exist_ok=True)
    (report_dir / "StaticResources" / "RegisteredResources").mkdir(parents=True, exist_ok=True)

    OUT.joinpath(f"{MODEL}.pbip").write_text(json.dumps({
        "version": "1.0",
        "artifacts": [{"report": {"path": f"{MODEL}.Report"}}],
        "settings": {"enableAutoRecovery": True},
    }, indent=2), encoding="utf-8")

    (model_dir / "definition.pbism").write_text(json.dumps({"version": "1.0", "settings": {}},
                                                           indent=2), encoding="utf-8")
    (model_dir / ".platform").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": MODEL},
        "config": {"version": "2.0", "logicalId": guid()},
    }, indent=2), encoding="utf-8")

    definition = model_dir / "definition"
    (definition / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1601\n",
                                              encoding="utf-8")
    (definition / "model.tmdl").write_text(
        "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
        "\tsourceQueryCulture: en-US\n\tdataAccessOptions\n\t\tlegacyRedirects\n"
        "\t\treturnErrorValuesAsNull\n", encoding="utf-8")
    (definition / "expressions.tmdl").write_text(
        'expression DataFolder = "' + str(CSV_DIR).replace("\\", "/") + '" '
        'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
        "\tannotation PBI_ResultType = Text\n", encoding="utf-8")

    for name in TABLES:
        write_table_tmdl(name, read_table(name))

    rels = json.loads((CSV_DIR / "relationships.json").read_text())
    rel_lines = []
    for r in rels:
        if r["from_table"] not in TABLES or r["to_table"] not in TABLES:
            continue
        rel_lines += [f"relationship {guid()}",
                      f"\tfromColumn: {r['from_table']}.{r['from_column']}",
                      f"\ttoColumn: {r['to_table']}.{r['to_column']}", ""]
    (definition / "relationships.tmdl").write_text("\n".join(rel_lines), encoding="utf-8")

    (report_dir / "definition.pbir").write_text(json.dumps({
        "version": "1.0",
        "datasetReference": {"byPath": {"path": f"../{MODEL}.SemanticModel"}},
    }, indent=2), encoding="utf-8")
    (report_dir / ".platform").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": MODEL},
        "config": {"version": "2.0", "logicalId": guid()},
    }, indent=2), encoding="utf-8")

    theme_src = ROOT / "powerbi" / "theme" / "aurora_theme.json"
    theme = json.loads(theme_src.read_text()) if theme_src.exists() else {"name": "ENTERPRISE 360"}
    theme["name"] = "ENTERPRISE 360 V3"
    (report_dir / "StaticResources" / "RegisteredResources" / "ENTERPRISE_360_V3.json").write_text(
        json.dumps(theme, indent=2), encoding="utf-8")

    report = {
        "config": json.dumps({
            "version": "5.43",
            "themeCollection": {"baseTheme": {"name": "CY24SU06"},
                                "customTheme": {"name": "ENTERPRISE 360 V3"}},
        }),
        "layoutOptimization": 0,
        "resourcePackages": [{
            "resourcePackage": {
                "name": "RegisteredResources", "type": 2,
                "items": [{"name": "ENTERPRISE_360_V3.json", "type": 202,
                           "path": "ENTERPRISE_360_V3.json"}],
            }
        }],
        "sections": build_pages(),
    }
    (report_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"PBIP written to {OUT}")
    print(f"  tables: {len(TABLES)}  measures: {len(MEASURES)}  pages: 8")


if __name__ == "__main__":
    main()
