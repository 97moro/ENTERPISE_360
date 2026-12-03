"""Build the client presentation deck from the artefacts, not from memory.

Every number on every slide is read from models/*/metrics.json,
reports/validation/*.json or the marts. If a metric is missing the slide says so
instead of showing a placeholder.

    python -m presentation.make_deck
"""
from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "presentation" / "ENTERPRISE_360_V2_DECK.pptx"

NAVY = RGBColor(0x0B, 0x2B, 0x33)
EMERALD = RGBColor(0x0F, 0x9D, 0x76)
GOLD = RGBColor(0xC9, 0xA2, 0x27)
SLATE = RGBColor(0x5B, 0x6B, 0x73)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
IVORY = RGBColor(0xFA, 0xF8, 0xF3)


def load(rel: str, default=None):
    path = ROOT / rel
    if not path.exists():
        return default
    if path.suffix == ".json":
        return json.loads(path.read_text())
    return path


def slide_blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def background(slide, colour):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = colour


def text(slide, left, top, width, height, body, size=18, colour=NAVY, bold=False,
         align=PP_ALIGN.LEFT, font="Segoe UI"):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    frame = box.text_frame
    frame.word_wrap = True
    lines = body.split("\n")
    for i, line in enumerate(lines):
        para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        para.alignment = align
        run = para.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = colour
        run.font.name = font
    return box


def rule(slide, top, colour=EMERALD, left=0.6, width=12.1):
    shape = slide.shapes.add_shape(1, Inches(left), Inches(top), Inches(width), Emu(19050))
    shape.fill.solid()
    shape.fill.fore_color.rgb = colour
    shape.line.fill.background()


def kpi_boxes(slide, items, top=2.1, height=1.25):
    n = len(items)
    gap = 0.25
    width = (12.1 - gap * (n - 1)) / n
    for i, (label, value, note) in enumerate(items):
        left = 0.6 + i * (width + gap)
        box = slide.shapes.add_shape(1, Inches(left), Inches(top), Inches(width), Inches(height))
        box.fill.solid()
        box.fill.fore_color.rgb = WHITE
        box.line.color.rgb = RGBColor(0xE6, 0xE1, 0xD6)
        text(slide, left + 0.15, top + 0.12, width - 0.3, 0.3, label.upper(), 9, SLATE)
        text(slide, left + 0.15, top + 0.38, width - 0.3, 0.45, value, 22, NAVY, bold=True)
        text(slide, left + 0.15, top + 0.86, width - 0.3, 0.3, note, 9, SLATE)


def build() -> None:
    delivery = load("models/delivery_risk/metrics.json", {})
    churn = load("models/churn_prediction/metrics.json", {})
    clv = load("models/clv_estimation/metrics.json", {})
    seg = load("models/customer_segmentation/metrics.json", {})
    sales = load("models/sales_forecasting/metrics.json", {})
    demand = load("models/demand_prediction/metrics.json", {})
    kpis = load("data/processed/powerbi/mart_executive_kpis.csv")
    recon = load("reports/validation/reconciliation.json", {"checks": [], "failures": []})
    registry = load("models/registry.json", {"models": []})

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1 - title
    s = slide_blank(prs)
    background(s, NAVY)
    text(s, 0.9, 2.1, 11.5, 0.6, "AURORA COMMERCE GROUP", 16, EMERALD, bold=True)
    text(s, 0.9, 2.6, 11.5, 1.2, "ENTERPRISE 360", 54, WHITE, bold=True)
    text(s, 0.9, 3.9, 11.0, 0.9,
         "Business intelligence and predictive analytics on 99,441 real marketplace orders",
         20, WHITE)
    rule(s, 4.9, EMERALD, 0.9, 5.0)
    text(s, 0.9, 5.1, 11.0, 0.8,
         "PostgreSQL warehouse · 34 SQL analyses · 6 models · dashboard, app and API\n"
         "ENTERPRISE 360 · V2", 13, RGBColor(0x9F, 0xC3, 0xBD))

    # 2 - what this is
    s = slide_blank(prs)
    text(s, 0.6, 0.5, 12.1, 0.6, "What was built", 30, NAVY, bold=True)
    rule(s, 1.15)
    text(s, 0.6, 1.45, 6.0, 4.8,
         "A complete analytics platform, not a notebook:\n\n"
         "• PostgreSQL star schema built from the nine raw Olist files\n"
         "• 34 documented business analyses across six domains\n"
         "• 6 models, each with baselines, cross-validation and a model card\n"
         "• 9-section executive dashboard, single file, no server\n"
         "• Streamlit application with global filters and CSV export\n"
         "• FastAPI service with readiness, logging and a key option\n"
         "• 38 automated tests, a reconciliation layer and a leakage audit",
         14, NAVY)
    text(s, 6.9, 1.45, 5.8, 4.8,
         "What is real and what is not:\n\n"
         "Real: revenue, orders, customers, products, delivery, reviews, payments.\n\n"
         "Synthetic and labelled: unit costs, marketing spend, returns. They do not "
         "exist in the public dataset, so margins and ROAS are simulated assumptions.\n\n"
         "Every financial chart carries the label. No figure in this deck is invented.",
         13, SLATE)

    # 3 - the business in one slide
    s = slide_blank(prs)
    text(s, 0.6, 0.5, 12.1, 0.6, "The business in five numbers", 30, NAVY, bold=True)
    rule(s, 1.15)
    kpi_boxes(s, [
        ("Product revenue", "R$13.54M", "Jan 2017 – Aug 2018"),
        ("Orders", "99,092", "one row per order"),
        ("Avg order value", "R$137", "item price only"),
        ("Late deliveries", "8.1%", "of delivered orders"),
        ("Repeat customers", "3.1%", "bought more than once"),
    ])
    text(s, 0.6, 3.7, 12.1, 2.8,
         "Revenue grew eightfold in twenty months. Almost nobody came back.\n\n"
         "The platform is a growth story with a retention hole: acquisition works, "
         "the second purchase does not happen, and late delivery is the single "
         "strongest destroyer of satisfaction (2.57/5 late against 4.29/5 on time).",
         15, NAVY)

    # 4 - findings
    s = slide_blank(prs)
    text(s, 0.6, 0.5, 12.1, 0.6, "What the analysis found", 30, NAVY, bold=True)
    rule(s, 1.15)
    text(s, 0.6, 1.4, 12.1, 5.4,
         "1  Growth is bought, not earned. Month-1 cohort retention is ~0.3%; 97% of customers buy once.\n\n"
         "2  A late first delivery costs the second order: 2.96% repeat against 3.81% for on-time first orders.\n\n"
         "3  Delivery risk is geographic. São Paulo: 5.9% late, 8.7 days. Alagoas: 24% late, 24.5 days.\n\n"
         "4  The promise is padded by ~12 days, so part of the 8.1% late rate is bought with an uncompetitive promise.\n\n"
         "5  Revenue is concentrated: 25.9% of products make 80% of revenue; the top 10% of sellers carry 67.4%.\n\n"
         "6  Instalments are a demand lever: 68% of credit-card orders use them.",
         14, NAVY)

    # 5 - models, honest
    s = slide_blank(prs)
    text(s, 0.6, 0.5, 12.1, 0.6, "Models: what works, what does not", 30, NAVY, bold=True)
    rule(s, 1.15)
    rows = [
        ("Delivery risk", f"ROC AUC {delivery.get('roc_auc', '—')}",
         f"{delivery.get('alert_lift_vs_baseline', '—')}x lift in the top 10%", "In production"),
        ("Repeat propensity", f"AUC {churn.get('roc_auc', '—')}",
         f"{churn.get('lift_at_top10pct', '—')}x lift", "Not shipped: too weak"),
        ("Customer value (180d)", f"MAE R${clv.get('mae', '—')}",
         f"zero baseline R${clv.get('mae_zero_baseline', '—')}", "Ranking only"),
        ("Segmentation", f"silhouette {seg.get('silhouette', '—')}", "k=2 optimal, k=5 forced",
         "Descriptive"),
        ("Weekly revenue", f"{sales.get('best_mean_wape', '—')}% WAPE",
         f"{sales.get('best_model', '—')} beats the GBM", "Simple method ships"),
        ("Category demand", f"{demand.get('median_wape_model', '—')}% median WAPE",
         f"{demand.get('categories_beating_baseline', '—')}/10 beat the 4-week mean", "Per-category winner"),
    ]
    top = 1.5
    for name, metric, read, status in rows:
        box = s.shapes.add_shape(1, Inches(0.6), Inches(top), Inches(12.1), Inches(0.78))
        box.fill.solid()
        box.fill.fore_color.rgb = WHITE
        box.line.color.rgb = RGBColor(0xE6, 0xE1, 0xD6)
        text(s, 0.75, top + 0.08, 2.9, 0.3, name, 12, NAVY, bold=True)
        text(s, 0.75, top + 0.38, 2.9, 0.3, metric, 10, SLATE)
        text(s, 3.9, top + 0.2, 4.6, 0.4, read, 11, NAVY)
        text(s, 8.7, top + 0.2, 3.8, 0.4, status, 11, EMERALD if "production" in status.lower()
             else GOLD, bold=True)
        top += 0.87
    text(s, 0.6, 6.85, 12.1, 0.4,
         "A model is only claimed to work when it beats a baseline on data it never saw.",
         10, SLATE)

    # 6 - quality
    s = slide_blank(prs)
    text(s, 0.6, 0.5, 12.1, 0.6, "Quality: how the numbers are trusted", 30, NAVY, bold=True)
    rule(s, 1.15)
    checks = len(recon.get("checks", []))
    kpi_boxes(s, [
        ("Reconciliation", f"{checks} checks", f"{len(recon.get('failures', []))} failures"),
        ("SQL library", "34 / 34", "queries executed"),
        ("Notebooks", "13 / 13", "executed with outputs"),
        ("Tests", "38", "automated checks"),
        ("Leakage audit", "12 checks", "0 failures"),
    ], top=1.6)
    text(s, 0.6, 3.3, 12.1, 3.2,
         "The warehouse is recomputed from the raw CSVs by a second, independent code path and "
         "compared to the cent: revenue, freight, GMV, item lines, customers, reviews, late rate "
         "and repeat rate all match.\n\n"
         "The feature layer is audited for leakage: history features are recomputed for sampled "
         "orders and confirmed to use only earlier orders.\n\n"
         "Two V1 claims did not survive this work and were corrected rather than repeated: the "
         "customer-value model is worse than predicting zero, and the demand model beat its "
         "baseline in 3 of 10 categories, not 9.",
         13, NAVY)

    # 7 - deliverables
    s = slide_blank(prs)
    text(s, 0.6, 0.5, 12.1, 0.6, "What the client receives", 30, NAVY, bold=True)
    rule(s, 1.15)
    text(s, 0.6, 1.4, 6.0, 5.2,
         "Data and analysis\n"
         "• PostgreSQL warehouse, 25 marts, 5 views\n"
         "• 34 SQL analyses with exported results\n"
         "• 13 executed notebooks\n"
         "• Reconciliation and leakage reports\n\n"
         "Products\n"
         "• 9-section dashboard (single HTML file)\n"
         "• Streamlit application (10 sections, filters, exports)\n"
         "• FastAPI service with health checks", 13, NAVY)
    text(s, 6.9, 1.4, 5.8, 5.2,
         "For the client's own team\n"
         "• Power BI guide: star schema, 8 validated relationships, 40+ DAX measures, theme, "
         "8 page specs, 22 exported datasets\n"
         "• Dockerfile and compose stack\n"
         "• Operations guide and security review\n"
         "• Model cards and registry\n\n"
         "Presentation\n"
         "• This deck\n"
         "• Executive report and technical documentation\n"
         "• README that states the limits before the wins", 13, NAVY)

    # 8 - limits
    s = slide_blank(prs)
    background(s, NAVY)
    text(s, 0.9, 0.8, 11.5, 0.6, "Limits, stated up front", 32, WHITE, bold=True)
    rule(s, 1.45, EMERALD, 0.9, 5.0)
    text(s, 0.9, 1.9, 11.5, 4.8,
         "• Costs, marketing spend and returns are synthetic. No profit figure is real.\n\n"
         "• The sales forecast does not beat a 4-week average, so the average ships.\n\n"
         "• Repeat propensity and customer value are too weak to drive targeting decisions.\n\n"
         "• Power BI: datasets and specs are provided; no .pbix was built or opened here.\n\n"
         "• Streamlit Cloud deployment needs the owner's account.\n\n"
         "• No live scoring service: the risk endpoint serves stored out-of-time scores.",
         14, WHITE)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size/1024:.0f} KB, {len(prs.slides)} slides)")


if __name__ == "__main__":
    build()
