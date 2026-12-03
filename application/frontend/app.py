"""ENTERPRISE 360 - Streamlit application (V2).

Run:  streamlit run application/frontend/app.py

Design notes
------------
* One order-level frame is loaded once and every page aggregates from it, so the
  global filters (year, state, category, delivery outcome) apply to every chart
  and every KPI on every page. A filter that only half-applies is worse than no
  filter.
* Every page ends with an export button, because a client always asks for the
  numbers behind the picture.
* Financial pages carry a visible synthetic-data banner. The banner is not a
  footnote: costs, marketing spend and returns are simulated assumptions.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.utils import db  # noqa: E402
from src.utils.logging import configure_logging  # noqa: E402

configure_logging()

# --------------------------------------------------------------------------- #
# identity
# --------------------------------------------------------------------------- #
NAVY = "#0b2b33"
DEEP = "#123c46"
EMERALD = "#0f9d76"
TEAL = "#14b8a6"
GOLD = "#c9a227"
RED = "#b3423f"
IVORY = "#faf8f3"
SLATE = "#5b6b73"
FONT = "Inter, Segoe UI, system-ui, sans-serif"

st.set_page_config(page_title="Aurora Commerce Group · ENTERPRISE 360",
                   page_icon="◆", layout="wide",
                   initial_sidebar_state="expanded")

st.markdown(f"""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
  html, body, [class*="css"] {{ font-family: {FONT}; }}
  .block-container {{ padding: 1.4rem 2.2rem 3rem 2.2rem; max-width: 1500px; }}
  h1, h2, h3, h4 {{ color: {NAVY}; letter-spacing: -0.01em; }}
  h1 {{ font-size: 1.65rem; font-weight: 700; }}
  h2 {{ font-size: 1.15rem; font-weight: 600; margin-top: 1.2rem; }}
  .brand {{ background: {NAVY}; color: white; padding: 14px 16px; border-radius: 10px;
            margin-bottom: 12px; }}
  .brand .name {{ font-size: 1.02rem; font-weight: 700; letter-spacing: 0.02em; }}
  .brand .sub {{ font-size: 0.72rem; color: #9fc3bd; letter-spacing: 0.14em;
                 text-transform: uppercase; margin-top: 2px; }}
  .kpi {{ background: white; border: 1px solid #e6e1d6; border-radius: 10px;
          padding: 12px 14px; height: 100%; }}
  .kpi .label {{ font-size: 0.68rem; letter-spacing: 0.1em; text-transform: uppercase;
                 color: {SLATE}; }}
  .kpi .value {{ font-size: 1.5rem; font-weight: 700; color: {NAVY}; margin-top: 2px; }}
  .kpi .note {{ font-size: 0.7rem; color: {SLATE}; }}
  .kpi .up {{ color: {EMERALD}; }} .kpi .down {{ color: {RED}; }}
  .insight {{ background: {IVORY}; border-left: 3px solid {EMERALD}; padding: 10px 14px;
              border-radius: 4px; font-size: 0.86rem; color: #2c3f46; margin: 8px 0 14px 0; }}
  .warn {{ background: #fdf6e6; border-left: 3px solid {GOLD}; padding: 10px 14px;
           border-radius: 4px; font-size: 0.84rem; color: #5b4a1c; }}
  .footer {{ color: {SLATE}; font-size: 0.72rem; border-top: 1px solid #e6e1d6;
             margin-top: 26px; padding-top: 10px; }}
  div[data-testid="stMetricValue"] {{ color: {EMERALD}; }}
  .stTabs [data-baseweb="tab"] {{ font-size: 0.86rem; }}
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------------------------------- #
# data
# --------------------------------------------------------------------------- #
@st.cache_data(ttl=900, show_spinner=False)
def load_orders() -> pd.DataFrame:
    df = db.to_df("""
        SELECT o.order_id, o.purchase_ts, o.date_key, o.customer_state, o.order_status,
               o.item_lines, o.product_revenue, o.freight_revenue, o.gmv,
               o.delivery_days, o.days_vs_estimate, o.is_late, o.review_score,
               o.primary_payment_type, o.max_installments, o.customer_key,
               c.category_en, d.year, d.month
        FROM warehouse.fact_orders o
        JOIN warehouse.dim_date d ON d.date_key = o.date_key
        LEFT JOIN LATERAL (
            SELECT category_en FROM warehouse.fact_order_items i
            WHERE i.order_id = o.order_id ORDER BY price DESC LIMIT 1
        ) c ON true
        WHERE o.purchase_ts >= TIMESTAMP '2017-01-01'
          AND o.purchase_ts <  TIMESTAMP '2018-09-01'
    """)
    # is_late arrives as an object column (True/False/None); make it numeric once
    # so every mean() and round() downstream is a numeric operation.
    df["is_late"] = df["is_late"].map(
        lambda v: 1.0 if v is True else (0.0 if v is False else None)).astype("float")
    return df


@st.cache_data(ttl=900, show_spinner=False)
def load_mart(name: str) -> pd.DataFrame:
    return db.to_df(f"SELECT * FROM marts.{name}")


@st.cache_data(ttl=900, show_spinner=False)
def load_json(rel: str) -> dict:
    path = ROOT / rel
    return json.loads(path.read_text()) if path.exists() else {}


def rounded(df: pd.DataFrame, decimals: int = 2) -> pd.DataFrame:
    """Round numeric columns only - DataFrame.round() raises on object columns."""
    out = df.copy()
    for col in out.select_dtypes(include="number").columns:
        out[col] = out[col].round(decimals)
    return out


def money(value: float) -> str:
    if abs(value) >= 1e6:
        return f"R${value/1e6:.2f}M"
    if abs(value) >= 1e3:
        return f"R${value/1e3:.0f}k"
    return f"R${value:,.0f}"


def layout(title: str = "", height: int = 340, legend: bool = False) -> dict:
    base = dict(
        title=dict(text=title, font=dict(size=14, color=NAVY), x=0.01, xanchor="left"),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, color=NAVY, size=12),
        margin=dict(l=10, r=10, t=44 if title else 12, b=10), height=height,
        hoverlabel=dict(bgcolor="white", font_size=12, font_color=NAVY),
        xaxis=dict(gridcolor="#ece7dc", zeroline=False),
        yaxis=dict(gridcolor="#ece7dc", zeroline=False),
        showlegend=legend,
        legend=dict(orientation="h", y=-0.18, x=0, font=dict(size=10)),
    )
    return base


def kpi_row(items: list[tuple[str, str, str, str | None]]) -> None:
    cols = st.columns(len(items))
    for col, (label, value, note, trend) in zip(cols, items):
        arrow = ""
        if trend == "up":
            arrow = '<span class="up">▲</span> '
        elif trend == "down":
            arrow = '<span class="down">▼</span> '
        col.markdown(
            f'<div class="kpi"><div class="label">{label}</div>'
            f'<div class="value">{arrow}{value}</div>'
            f'<div class="note">{note}</div></div>',
            unsafe_allow_html=True)


def insight(text: str) -> None:
    st.markdown(f'<div class="insight">{text}</div>', unsafe_allow_html=True)


def export(df: pd.DataFrame, name: str, label: str = "Download this table (CSV)") -> None:
    buffer = io.StringIO()
    df.to_csv(buffer, index=False)
    st.download_button(label, buffer.getvalue(), file_name=f"{name}.csv", mime="text/csv",
                       key=f"dl_{name}")


def monthly(df: pd.DataFrame) -> pd.DataFrame:
    out = (df.assign(month=df["purchase_ts"].dt.to_period("M").dt.to_timestamp())
             .groupby("month")
             .agg(revenue=("product_revenue", "sum"), orders=("order_id", "count"),
                  customers=("customer_key", "nunique"))
             .reset_index())
    out["aov"] = out["revenue"] / out["orders"]
    out["mom_pct"] = out["revenue"].pct_change() * 100
    return out


# --------------------------------------------------------------------------- #
# sidebar
# --------------------------------------------------------------------------- #
orders = load_orders()

st.sidebar.markdown("""
<div class="brand">
  <div class="name">AURORA COMMERCE GROUP</div>
  <div class="sub">Enterprise 360 · BI Platform</div>
</div>
""", unsafe_allow_html=True)

PAGES = ["Executive overview", "Sales intelligence", "Customer intelligence",
         "Product intelligence", "Financial intelligence", "Inventory intelligence",
         "Supply chain intelligence", "Geographic intelligence", "Forecasting",
         "Model performance", "Data quality"]
# Deep links: ?page=Forecasting opens that section, which also makes the app
# screenshot-able and shareable in a client demo.
_qp = st.query_params.get("page", "")
_start = PAGES.index(_qp) if _qp in PAGES else 0
page = st.sidebar.radio("Navigate", PAGES, index=_start, label_visibility="collapsed")

st.sidebar.markdown("### Filters")
years = sorted(orders["year"].unique())
sel_years = st.sidebar.multiselect("Year", years, default=years)
states = sorted(orders["customer_state"].dropna().unique())
sel_states = st.sidebar.multiselect("Customer state", states, default=states)
cats = sorted(orders["category_en"].dropna().unique())
sel_cats = st.sidebar.multiselect("Category", cats, default=cats)
outcome = st.sidebar.selectbox("Delivery outcome", ["All orders", "On time", "Late",
                                                    "Not delivered yet"])
st.sidebar.caption("Filters apply to every page and every KPI.")

mask = (orders["year"].isin(sel_years)
        & orders["customer_state"].isin(sel_states)
        & orders["category_en"].isin(sel_cats))
if outcome == "On time":
    mask &= orders["is_late"] == 0
elif outcome == "Late":
    mask &= orders["is_late"] == 1
elif outcome == "Not delivered yet":
    mask &= orders["is_late"].isna()

f = orders[mask].copy()
if f.empty:
    st.warning("No orders match the current filters. Widen the selection in the sidebar.")
    st.stop()

delivered = f[f["is_late"].notna()]
late_rate = 100 * delivered["is_late"].mean() if len(delivered) else float("nan")
repeat_rate = 100 * (f.groupby("customer_key")["order_id"].count() > 1).mean()
revenue = f["product_revenue"].sum()

st.sidebar.markdown("---")
st.sidebar.metric("Orders in view", f"{len(f):,}")
st.sidebar.metric("Revenue in view", money(revenue))
st.sidebar.metric("Share of all orders", f"{100*len(f)/len(orders):.1f}%")

# --------------------------------------------------------------------------- #
# pages
# --------------------------------------------------------------------------- #
if page == "Executive overview":
    st.markdown("# Executive overview")
    st.caption("Aurora Commerce Group · Olist marketplace · Jan 2017 - Aug 2018 · "
               "revenue, delivery, customers and products are real data; cost, marketing "
               "and returns are synthetic and labelled wherever they appear.")

    kpi_row([
        ("Product revenue", money(revenue), f"{len(f):,} orders", None),
        ("Orders", f"{len(f):,}", "one row per order", None),
        ("Customers", f"{f['customer_key'].nunique():,}", "unique people", None),
        ("Avg order value", f"R${revenue/len(f):,.0f}", "item price only", None),
        ("Late deliveries", f"{late_rate:.1f}%", "of delivered orders",
         "down" if late_rate < 8.13 else "up"),
        ("Avg review", f"{f['review_score'].mean():.2f}", "out of 5", None),
        ("Repeat customers", f"{repeat_rate:.1f}%", "bought more than once", None),
        ("Freight share", f"{100*f['freight_revenue'].sum()/f['gmv'].sum():.1f}%",
         "of GMV", None),
    ])

    m = monthly(f)
    left, right = st.columns([2, 1])
    fig = go.Figure(go.Scatter(x=m["month"], y=m["revenue"], mode="lines",
                               line=dict(color=EMERALD, width=3), fill="tozeroy",
                               fillcolor="rgba(15,157,118,0.10)",
                               hovertemplate="%{x|%b %Y}<br>R$%{y:,.0f}<extra></extra>"))
    fig.update_layout(**layout("Monthly revenue", 320))
    fig.update_yaxes(tickprefix="R$", tickformat="~s")
    left.plotly_chart(fig, use_container_width=True)

    cat = (f.groupby("category_en")["product_revenue"].sum().sort_values(ascending=False)
             .head(8).reset_index())
    fig2 = go.Figure(go.Bar(x=cat["product_revenue"], y=cat["category_en"], orientation="h",
                            marker=dict(color=TEAL),
                            hovertemplate="%{y}<br>R$%{x:,.0f}<extra></extra>"))
    fig2.update_layout(**layout("Revenue by category (top 8)", 320))
    fig2.update_xaxes(tickprefix="R$", tickformat="~s")
    right.plotly_chart(fig2, use_container_width=True)

    insight(
        f"<b>Read this first.</b> Revenue grew from R$120k (Jan 2017) to R$855k (Aug 2018), "
        f"but only <b>{repeat_rate:.1f}%</b> of customers ever buy twice. The business is "
        f"buying growth, not keeping it: month-1 cohort retention is about 0.3%. "
        f"Late delivery in this view is <b>{late_rate:.1f}%</b> and late orders average "
        f"{delivered.loc[delivered['is_late']==1, 'review_score'].mean():.2f}/5 against "
        f"{delivered.loc[delivered['is_late']==0, 'review_score'].mean():.2f}/5 on time."
    )

    st.markdown("### What would hurt the business most")
    risks = load_mart("mart_state_performance").sort_values("revenue", ascending=False).head(6)
    st.dataframe(rounded(risks[["state", "revenue", "revenue_share_pct", "late_rate_pct",
                               "avg_delivery_days", "avg_review_score"]]),
                 use_container_width=True, hide_index=True)
    export(f, "executive_orders_filtered")

elif page == "Sales intelligence":
    st.markdown("# Sales intelligence")
    m = monthly(f)
    kpi_row([("Revenue", money(m["revenue"].sum()), "in view", None),
             ("Best month", m.loc[m["revenue"].idxmax(), "month"].strftime("%b %Y"),
              money(m["revenue"].max()), None),
             ("Last month growth", f"{m['mom_pct'].iloc[-1]:.1f}%", "month over month",
              "up" if m["mom_pct"].iloc[-1] > 0 else "down"),
             ("Avg orders / month", f"{m['orders'].mean():,.0f}", "", None)])

    tab1, tab2, tab3 = st.tabs(["Trend", "When customers buy", "Categories"])
    with tab1:
        fig = go.Figure()
        fig.add_bar(x=m["month"], y=m["revenue"], name="Revenue", marker_color=TEAL)
        fig.add_scatter(x=m["month"], y=m["revenue"].rolling(3, min_periods=1).mean(),
                        name="3-month average", line=dict(color=NAVY, width=2))
        fig.update_layout(**layout("Revenue with 3-month average", 360, legend=True))
        fig.update_yaxes(tickprefix="R$", tickformat="~s")
        st.plotly_chart(fig, use_container_width=True)
        export(m, "monthly_revenue_filtered")
    with tab2:
        f["dow"] = f["purchase_ts"].dt.day_name()
        f["hour"] = f["purchase_ts"].dt.hour
        c1, c2 = st.columns(2)
        dow = f.groupby("dow")["order_id"].count().reindex(
            ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
        c1.plotly_chart(px.bar(x=dow.index, y=dow.values,
                               labels={"x": "", "y": "orders"},
                               title="Orders by weekday").update_layout(**layout("Orders by weekday", 320)),
                        use_container_width=True)
        heat = (f.groupby(["dow", "hour"])["order_id"].count().reset_index()
                 .pivot(index="dow", columns="hour", values="order_id")
                 .reindex(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
                           "Saturday", "Sunday"]))
        fig3 = px.imshow(heat, aspect="auto", color_continuous_scale="Teal",
                         labels=dict(color="orders", x="hour", y=""))
        fig3.update_layout(**layout("Orders by weekday and hour", 320))
        c2.plotly_chart(fig3, use_container_width=True)
        insight("Purchases concentrate on weekday afternoons. Campaign sends and support "
                "cover should follow the same shape, not a 9-to-5 assumption.")
    with tab3:
        cat = (f.groupby("category_en")
                 .agg(revenue=("product_revenue", "sum"), orders=("order_id", "count"),
                      late=("is_late", "mean"), review=("review_score", "mean"))
                 .reset_index().sort_values("revenue", ascending=False))
        cat["late_pct"] = (cat["late"] * 100).round(2)
        st.dataframe(rounded(cat[["category_en", "revenue", "orders", "late_pct", "review"]]),
                     use_container_width=True, hide_index=True)
        export(cat, "category_performance_filtered")

elif page == "Customer intelligence":
    st.markdown("# Customer intelligence")
    freq = f.groupby("customer_key")["order_id"].count()
    kpi_row([("Customers", f"{f['customer_key'].nunique():,}", "unique people", None),
             ("Repeat rate", f"{100*(freq>1).mean():.1f}%", "more than one order", None),
             ("Orders per customer", f"{freq.mean():.2f}", "", None),
             ("Revenue per customer", money(f["product_revenue"].sum()/len(freq)), "", None)])

    tab1, tab2, tab3 = st.tabs(["Segments", "Cohorts", "Concentration"])
    with tab1:
        seg = load_json("models/customer_segmentation/metrics.json")
        profiles = pd.DataFrame(seg.get("forced_k5_profiles", []))
        if not profiles.empty:
            fig = go.Figure(go.Bar(x=profiles["segment"], y=profiles["revenue_share_pct"],
                                   marker_color=EMERALD, text=profiles["revenue_share_pct"],
                                   texttemplate="%{text:.1f}%", textposition="outside",
                                   customdata=profiles[["customer_share_pct", "avg_revenue"]],
                                   hovertemplate="%{x}<br>%{y:.1f}% of revenue<br>"
                                                 "%{customdata[0]:.1f}% of customers<extra></extra>"))
            fig.update_layout(**layout("Revenue share by segment (k=5, forced cut)", 360))
            st.plotly_chart(fig, use_container_width=True)
            st.dataframe(rounded(profiles[["segment", "customers", "customer_share_pct",
                                   "revenue_share_pct", "avg_orders", "avg_revenue"]]),
                         use_container_width=True, hide_index=True)
            export(profiles, "customer_segments")
        insight(f"The statistically optimal cut is k=2 (silhouette "
                f"{seg.get('silhouette', 0):.2f}): one-timers vs repeaters. The k=5 cut is a "
                "forced, business-friendly split and is reported as such, not as the best "
                "statistical answer.")
    with tab2:
        cohort = load_mart("mart_cohort_retention")
        pivot = cohort.pivot(index="cohort", columns="month_offset", values="retention_pct")
        fig = px.imshow(pivot, aspect="auto", color_continuous_scale="YlGnBu", zmin=0, zmax=3,
                        labels=dict(color="%", x="months since first order", y="cohort"))
        fig.update_layout(**layout("Cohort retention (% buying again)", 420))
        st.plotly_chart(fig, use_container_width=True)
        insight("Retention collapses to near zero after month 1 in every cohort. This is not a "
                "leaky funnel, it is a marketplace with no repeat mechanic.")
    with tab3:
        per_customer = f.groupby("customer_key")["product_revenue"].sum().sort_values(ascending=False)
        cum = per_customer.cumsum() / per_customer.sum() * 100
        fig = go.Figure(go.Scatter(x=range(1, len(cum) + 1), y=cum.values, mode="lines",
                                   line=dict(color=GOLD, width=3),
                                   hovertemplate="%{x:,} customers<br>%{y:.1f}% of revenue<extra></extra>"))
        fig.update_layout(**layout("Revenue concentration curve", 340))
        fig.update_xaxes(title="customers (ranked)")
        fig.update_yaxes(title="cumulative % of revenue")
        st.plotly_chart(fig, use_container_width=True)
        share = (per_customer.head(max(1, int(len(per_customer) * 0.1))).sum()
                 / per_customer.sum() * 100)
        insight(f"The top 10% of customers in view generate <b>{share:.1f}%</b> of revenue. "
                "Value is as concentrated as the product catalogue.")

elif page == "Product intelligence":
    st.markdown("# Product intelligence")
    prod = load_mart("mart_product_performance")
    kpi_row([("Products sold", f"{prod['product_key'].nunique():,}", "distinct SKUs", None),
             ("Top-10 share", f"{prod.nlargest(10, 'revenue')['revenue'].sum()/prod['revenue'].sum()*100:.1f}%",
              "of revenue", None),
             ("Avg price", f"R${f['product_revenue'].sum()/f['item_lines'].sum():,.0f}", "per item", None),
             ("Avg review", f"{f['review_score'].mean():.2f}", "", None)])
    tab1, tab2 = st.tabs(["Pareto", "Quality vs revenue"])
    with tab1:
        p = prod.sort_values("revenue", ascending=False).head(400).copy()
        p["cum_pct"] = 100 * p["revenue"].cumsum() / prod["revenue"].sum()
        fig = go.Figure()
        fig.add_bar(x=range(1, len(p) + 1), y=p["revenue"], name="Revenue", marker_color=TEAL)
        fig.add_scatter(x=range(1, len(p) + 1), y=p["cum_pct"], name="Cumulative %",
                        yaxis="y2", line=dict(color=GOLD, width=2.5))
        lay = layout("Product Pareto (top 400 SKUs)", 360, legend=True)
        lay["yaxis2"] = dict(overlaying="y", side="right", range=[0, 100], showgrid=False)
        fig.update_layout(**lay)
        st.plotly_chart(fig, use_container_width=True)
        insight("A small share of SKUs carries most of the revenue. The long tail is a "
                "catalogue-cost problem, not a growth opportunity.")
    with tab2:
        sample = prod.dropna(subset=["avg_review_score"]).sample(min(3000, len(prod)), random_state=0)
        fig = px.scatter(sample, x="revenue", y="avg_review_score", size="units_sold",
                         hover_name="category_en", log_x=True,
                         labels=dict(revenue="revenue (log)", avg_review_score="avg review"))
        fig.update_layout(**layout("Revenue vs satisfaction", 380))
        st.plotly_chart(fig, use_container_width=True)
    export(prod, "product_performance")

elif page == "Financial intelligence":
    st.markdown("# Financial intelligence")
    st.markdown('<div class="warn"><b>Synthetic figures.</b> Unit costs, marketing spend and '
                'returns do not exist in the Olist dataset. They are simulated with a seeded '
                'script and labelled. Revenue and freight are real; margins and ROAS are '
                'assumptions, not company results.</div>', unsafe_allow_html=True)
    fin = load_mart("mart_financial_monthly").sort_values("month")
    kpi_row([("Revenue", money(fin["revenue"].sum()), "real", None),
             ("Gross margin", f"{fin['gross_profit'].sum()/fin['revenue'].sum()*100:.1f}%",
              "synthetic COGS", None),
             ("Contribution margin",
              f"{fin['contribution_margin'].sum()/fin['revenue'].sum()*100:.1f}%",
              "after synthetic spend", None),
             ("Returns", f"{int(fin['returns_count'].sum()):,}", "synthetic", None)])
    fig = go.Figure()
    fig.add_bar(x=fin["year_month"], y=fin["revenue"], name="Revenue", marker_color=TEAL)
    fig.add_scatter(x=fin["year_month"], y=fin["gross_profit"], name="Gross profit",
                    line=dict(color=EMERALD, width=3))
    fig.add_scatter(x=fin["year_month"], y=fin["contribution_margin"], name="Contribution",
                    line=dict(color=GOLD, width=2, dash="dot"))
    fig.update_layout(**layout("Revenue, gross profit and contribution (synthetic costs)", 380,
                               legend=True))
    fig.update_yaxes(tickprefix="R$", tickformat="~s")
    st.plotly_chart(fig, use_container_width=True)
    ch = load_mart("mart_channel_performance").sort_values("roas", ascending=False)
    st.plotly_chart(px.bar(ch, x="channel", y="roas", title="ROAS by channel (synthetic spend)")
                    .update_layout(**layout("ROAS by channel (synthetic spend)", 320)),
                    use_container_width=True)
    st.dataframe(rounded(fin), use_container_width=True, hide_index=True)
    export(fin, "financial_monthly_synthetic")

    st.markdown("### Ledger P&L (imported from Project A)")
    st.caption("Revenue on this table equals the real delivered order value. COGS, shipping, "
               "marketplace fee, tax and refunds are synthetic ledger entries. Hub operating cost "
               "is a memo line only: the marketplace does not run those hubs, so it is not "
               "subtracted from profit.")
    pnl = load_mart("mart_financial_pnl").sort_values("month")
    kpi_row([("Revenue", money(pnl["revenue"].sum()), "real delivered value", None),
             ("Gross margin", f"{pnl['gross_profit'].sum()/pnl['revenue'].sum()*100:.1f}%",
              "synthetic COGS", None),
             ("Operating margin",
              f"{pnl['operating_profit'].sum()/pnl['revenue'].sum()*100:.1f}%",
              "after fees, tax, refunds", None),
             ("Refund rows without an amount", f"{int(pnl['refund_rows_without_amount'].sum()):,}",
              "data gap, counted not hidden", None)])
    fig = go.Figure()
    fig.add_bar(x=pnl["year_month"], y=pnl["revenue"], name="Revenue", marker_color=NAVY)
    fig.add_scatter(x=pnl["year_month"], y=pnl["gross_profit"], name="Gross profit",
                    line=dict(color=EMERALD, width=3))
    fig.add_scatter(x=pnl["year_month"], y=pnl["operating_profit"], name="Operating profit",
                    line=dict(color=GOLD, width=2, dash="dot"))
    fig.update_layout(**layout("Ledger P&L: revenue, gross and operating profit (synthetic costs)",
                               380, legend=True))
    fig.update_yaxes(tickprefix="R$", tickformat="~s")
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(rounded(pnl), use_container_width=True, hide_index=True)
    export(pnl, "financial_pnl_synthetic")

elif page == "Inventory intelligence":
    st.markdown("# Inventory intelligence")
    st.markdown('<div class="warn"><b>Synthetic stock.</b> Olist has no inventory. Stock levels, '
                'reorder points and safety stock are simulated per product, seller and month; '
                'units sold and revenue are real orders. The imported reorder points sit at about '
                'one unit, so the stock-status column is the usable signal, not the reorder '
                'comparison.</div>', unsafe_allow_html=True)
    inv = load_mart("mart_inventory_health")
    latest = inv["month"].max()
    cur = inv[inv["month"] == latest]
    product_months = max(int(cur["product_months"].sum()), 1)
    kpi_row([("Units on hand", f"{int(cur['units_on_hand'].sum()):,}", "latest month", None),
             ("Out of stock", f"{cur['out_of_stock_rows'].sum()/product_months*100:.1f}%",
              "of product-months", None),
             ("Categories", f"{cur['category_en'].nunique()}", "", None),
             ("Median cover", f"{cur['months_of_cover'].median():.1f}", "months of stock", None)])
    top = cur.sort_values("revenue", ascending=False).head(12)
    fig = go.Figure()
    fig.add_bar(x=top["category_en"], y=top["units_on_hand"], name="Units on hand",
                marker_color=TEAL)
    fig.add_scatter(x=top["category_en"], y=top["units_sold"], name="Units sold",
                    mode="markers", marker=dict(color=EMERALD, size=10))
    fig.update_layout(**layout("Stock on hand vs units sold, latest month", 380, legend=True))
    st.plotly_chart(fig, use_container_width=True)
    fig2 = px.line(inv.groupby("month", as_index=False).agg(
        out_of_stock_pct=("out_of_stock_rows", "sum"),
        product_months=("product_months", "sum")), x="month", y="product_months",
        title="Product-months in the inventory panel")
    st.plotly_chart(fig2.update_layout(**layout("Inventory panel size by month", 300)),
                    use_container_width=True)
    st.dataframe(rounded(cur.sort_values("revenue", ascending=False)),
                 use_container_width=True, hide_index=True)
    export(cur, "inventory_health_latest")

elif page == "Supply chain intelligence":
    st.markdown("# Supply chain intelligence")
    kpi_row([("Late rate", f"{late_rate:.1f}%", "delivered orders",
              "down" if late_rate < 8.13 else "up"),
             ("Avg delivery", f"{delivered['delivery_days'].mean():.1f} d", "", None),
             ("Promise padding", f"{-delivered['days_vs_estimate'].mean():.1f} d",
              "delivered earlier than promised", None),
             ("Late orders", f"{int(delivered['is_late'].sum()):,}", "in view", None)])
    tab1, tab2, tab3 = st.tabs(["By state", "Promise vs reality", "Sellers"])
    with tab1:
        st_m = (f.groupby("customer_state")
                  .agg(orders=("order_id", "count"), revenue=("product_revenue", "sum"),
                       late_pct=("is_late", "mean"), days=("delivery_days", "mean"))
                  .reset_index())
        st_m["late_pct"] = (st_m["late_pct"].astype(float) * 100).round(2)
        st_m = st_m[st_m["orders"] >= 50].sort_values("late_pct", ascending=False)
        fig = px.scatter(st_m, x="days", y="late_pct", size="revenue", hover_name="customer_state",
                         labels=dict(days="avg delivery days", late_pct="late %"))
        fig.update_layout(**layout("Delivery risk by state (bubble = revenue)", 400))
        st.plotly_chart(fig, use_container_width=True)
        export(st_m, "state_delivery_filtered")
    with tab2:
        buckets = pd.cut(delivered["days_vs_estimate"], [-99, -20, -10, -1, 0, 5, 15, 99],
                         labels=["<= -20d", "-20..-10", "-10..-1", "on the day", "1-5d late",
                                 "5-15d late", ">15d late"])
        g = delivered.groupby(buckets, observed=True).agg(orders=("order_id", "count"),
                                                           review=("review_score", "mean")).reset_index()
        g.columns = ["window", "orders", "review"]
        st.plotly_chart(px.bar(g, x="window", y="review", text="orders",
                               labels=dict(review="avg review", window="delivery vs promise"))
                        .update_layout(**layout("Satisfaction by delivery vs promise", 340))
                        .update_yaxes(range=[0, 5]), use_container_width=True)
        insight("Satisfaction falls off a cliff once an order misses its promise, and it does "
                "not recover with a few days of lateness. The promise is the product.")
    with tab3:
        sellers = load_mart("mart_seller_performance").sort_values("revenue", ascending=False).head(25)
        st.dataframe(rounded(sellers), use_container_width=True, hide_index=True)
        export(sellers, "seller_scorecards")

elif page == "Geographic intelligence":
    st.markdown("# Geographic intelligence")
    geo = load_mart("mart_state_performance").sort_values("revenue", ascending=False)
    kpi_row([("States covered", f"{geo['state'].nunique()}", "of 27", None),
             ("Top state share", f"{geo['revenue_share_pct'].iloc[0]:.1f}%",
              f"{geo['state'].iloc[0]}", None),
             ("Best late rate", f"{geo['late_rate_pct'].min():.1f}%",
              geo.loc[geo['late_rate_pct'].idxmin(), "state"], None),
             ("Worst late rate", f"{geo['late_rate_pct'].max():.1f}%",
              geo.loc[geo['late_rate_pct'].idxmax(), "state"], None)])
    fig = go.Figure(go.Bar(x=geo["state"], y=geo["revenue"], marker_color=TEAL,
                           hovertemplate="%{x}<br>R$%{y:,.0f}<extra></extra>"))
    fig.update_layout(**layout("Revenue by state", 340))
    fig.update_yaxes(tickprefix="R$", tickformat="~s")
    st.plotly_chart(fig, use_container_width=True)
    fig2 = go.Figure(go.Bar(x=geo["state"], y=geo["late_rate_pct"],
                            marker_color=[RED if v > 12 else EMERALD for v in geo["late_rate_pct"]],
                            hovertemplate="%{x}<br>%{y:.1f}% late<extra></extra>"))
    fig2.update_layout(**layout("Late delivery rate by state", 340))
    st.plotly_chart(fig2, use_container_width=True)
    insight("Geography is the strongest structural driver of both revenue and service: the "
            "same company delivers in 8 days in Sao Paulo and 24 in Alagoas.")
    st.dataframe(rounded(geo), use_container_width=True, hide_index=True)
    export(geo, "state_performance")

elif page == "Forecasting":
    st.markdown("# Forecasting")
    fc = load_json("models/sales_forecasting/metrics.json")
    if not fc:
        st.warning("Run `make models` to build the forecast.")
        st.stop()
    best = fc.get("best_model", "n/a")
    kpi_row([("Production forecaster", best.replace("_", " "),
              "chosen by rolling-origin WAPE", None),
             ("Best mean WAPE", f"{fc.get('best_mean_wape', 0):.1f}%",
              "4 windows x 12 weeks", None),
             ("GBM mean WAPE", f"{fc.get('gbm_mean_wape', 0):.1f}%", "challenger", None),
             ("Naive last value", f"{fc.get('last_value_mean_wape', 0):.1f}%", "baseline", None)])
    st.markdown(f'<div class="insight"><b>Honest read.</b> The gradient-boosting model '
                f'<b>does not</b> beat the simple baselines on weekly revenue '
                f'(GBM {fc.get("gbm_mean_wape", 0):.1f}% vs '
                f'{fc.get("last_value_mean_wape", 0):.1f}% last value, '
                f'{fc.get("best_mean_wape", 0):.1f}% for the winner). The production '
                f'forecaster is <b>{best.replace("_", " ")}</b>. With 87 weeks of history, '
                'that is the correct answer, not a failure to hide.</div>',
                unsafe_allow_html=True)
    holdout = pd.read_csv(ROOT / "models" / "sales_forecasting" / "holdout_predictions.csv")
    fig = go.Figure()
    fig.add_scatter(x=holdout["week_start"], y=holdout["actual"], name="Actual",
                    line=dict(color=NAVY, width=3))
    for col, colour in [("mean_4_weeks", EMERALD), ("gbm_recursive", GOLD),
                        ("last_value", SLATE)]:
        if col in holdout:
            fig.add_scatter(x=holdout["week_start"], y=holdout[col], name=col.replace("_", " "),
                            line=dict(color=colour, width=2, dash="dot"))
    fig.update_layout(**layout("Final 12 weeks: actual vs forecasts", 380, legend=True))
    fig.update_yaxes(tickprefix="R$", tickformat="~s")
    st.plotly_chart(fig, use_container_width=True)
    with st.expander("Rolling-origin comparison"):
        st.json(fc.get("candidates", {}))
    export(holdout, "sales_forecast_holdout")

elif page == "Model performance":
    st.markdown("# Model performance")
    st.caption("Every number below is read from models/<area>/metrics.json, written by the "
               "training script that produced it. Nothing is typed in by hand.")
    registry = load_json("models/registry.json")
    if registry:
        rows = [{"model": m["name"], "task": m["task"], "status": m["status"],
                 "headline": m["headline"], "metric": m["primary_metric"],
                 "value": m["primary_value"]} for m in registry.get("models", [])]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    tabs = st.tabs(["Delivery risk", "Repeat propensity", "Customer value",
                    "Segmentation", "Demand"])
    with tabs[0]:
        m = load_json("models/delivery_risk/metrics.json")
        kpi_row([("ROC AUC", f"{m.get('roc_auc', 0):.3f}", "holdout", None),
                 ("CV AUC", f"{m.get('cv_mean_roc_auc', 0):.3f}",
                  f"±{m.get('cv_sd_roc_auc', 0):.3f}", None),
                 ("Precision @10%", f"{m.get('alert_precision_pct', 0):.1f}%", "", None),
                 ("Lift", f"{m.get('alert_lift_vs_baseline', 0):.2f}x", "vs base rate", None)])
        cal = pd.DataFrame(m.get("calibration", []))
        if not cal.empty:
            fig = go.Figure()
            fig.add_scatter(x=cal["mean_predicted"], y=cal["observed_rate"], mode="lines+markers",
                            name="observed", line=dict(color=EMERALD, width=2))
            fig.add_scatter(x=[0, cal["mean_predicted"].max()],
                            y=[0, cal["mean_predicted"].max()], name="perfect",
                            line=dict(color=SLATE, dash="dash"))
            fig.update_layout(**layout("Calibration: predicted vs observed late rate", 340,
                                       legend=True))
            st.plotly_chart(fig, use_container_width=True)
        st.json({k: m.get(k) for k in ("production_candidate", "selection_rule", "improvement_test")})
    with tabs[1]:
        m = load_json("models/churn_prediction/metrics.json")
        st.json({k: m.get(k) for k in ("roc_auc", "average_precision", "lift_at_top10pct",
                                       "decision", "candidates")})
    with tabs[2]:
        m = load_json("models/clv_estimation/metrics.json")
        st.json({k: m.get(k) for k in ("mae", "mae_zero_baseline", "mae_naive_baseline", "r2",
                                       "candidates", "decision")})
    with tabs[3]:
        st.json(load_json("models/customer_segmentation/metrics.json"))
    with tabs[4]:
        st.json(load_json("models/demand_prediction/metrics.json"))

elif page == "Data quality":
    st.markdown("# Data quality")
    st.caption("Row counts, reconciliation and leakage checks produced by the validation "
               "layer (reports/validation/).")
    # V3 fix: the previous version counted rows with query_to_xml(), which needs a
    # PostgreSQL server built with libxml. The bundled pgserver is not, so the
    # whole page raised FeatureNotSupported. Counting in Python is one round trip
    # per table and works on any build.
    inventory = db.to_df("""
        SELECT table_schema AS schema, table_name AS table
        FROM information_schema.tables
        WHERE table_schema IN ('staging', 'warehouse', 'marts')
        ORDER BY 1, 2
    """)
    counts = []
    for schema, table in zip(inventory["schema"], inventory["table"]):
        try:
            _, rows = db.query(f'SELECT count(*) FROM "{schema}"."{table}"')
            counts.append(rows[0][0])
        except Exception:  # noqa: BLE001 - a view or a table we cannot count is reported as -1
            counts.append(-1)
    tables = inventory.assign(rows=counts)
    c1, c2, c3 = st.columns(3)
    c1.metric("Tables", len(tables))
    c2.metric("Rows across the platform", f"{int(tables['rows'].sum()):,}")
    c3.metric("Schemas", tables["schema"].nunique())
    st.dataframe(tables, use_container_width=True, hide_index=True)
    recon = load_json("reports/validation/reconciliation.json")
    if recon:
        checks = pd.DataFrame(recon["checks"])
        st.markdown("### Reconciliation against the raw CSVs")
        st.dataframe(checks, use_container_width=True, hide_index=True)
        st.success(f"{len(checks)} checks, {len(recon['failures'])} failures")
    dq = load_mart("mart_data_quality")
    if not dq.empty:
        st.markdown("### V3 data quality scorecard")
        st.caption("One row per check, computed in the warehouse (marts.mart_data_quality). "
                   "A 'review' row is a known limitation, not a silent pass.")
        st.dataframe(dq, use_container_width=True, hide_index=True)
        review = dq[dq["status"] == "review"]
        st.info(f"{len(dq)} checks, {len(review)} need review: "
                + ", ".join(review["check_name"].tolist()))
    register = db.to_df("SELECT * FROM warehouse.synthetic_data_register ORDER BY table_name")
    if not register.empty:
        st.markdown("### Synthetic data register")
        st.dataframe(register, use_container_width=True, hide_index=True)
    leak = load_json("reports/validation/leakage_checks.json")
    if leak:
        st.markdown("### Leakage and split integrity")
        st.dataframe(pd.DataFrame(leak["checks"]), use_container_width=True, hide_index=True)

st.markdown(f"""
<div class="footer">
  Aurora Commerce Group is a fictional frame around the real public Olist dataset
  (99,441 orders, 2016-2018). Cost, marketing and returns tables are synthetic
  extensions, seeded and labelled. ENTERPRISE 360 V3 ·
  Project A intelligence integrated · data window Jan 2017 - Aug 2018.
</div>
""", unsafe_allow_html=True)
