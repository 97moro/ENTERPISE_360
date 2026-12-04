"""Build the ENTERPRISE 360 V2 dashboard: one self-contained HTML file.

Design
------
* The data is aggregated in PostgreSQL into a small period cube (month x state x
  category) and embedded as JSON, so the page runs from `file://` or GitHub Pages
  with no server and no API key.
* The filter bar (year / state / category) re-aggregates that cube in the
  browser. Every chart in the *Performance* group follows the filters; the
  *Portfolio* group (cohorts, segments, products, models) is explicitly labelled
  as the full-portfolio view, because those cuts cannot be recomputed from a
  three-dimensional cube without lying about the numbers.
* Each panel has a CSV download of exactly what is on screen.

    python -m dashboards.build_dashboard
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils import db  # noqa: E402

OUT = ROOT / "dashboards" / "index.html"
LEGACY = ROOT / "dashboards" / "executive" / "index.html"


def q(sql: str) -> pd.DataFrame:
    return db.to_df(sql)


def build_data() -> dict:
    cube = q("""
        SELECT d.year,
               o.customer_state AS state,
               coalesce(c.category_en, 'unknown') AS category,
               to_char(date_trunc('month', o.purchase_ts), 'YYYY-MM') AS month,
               count(*)                                              AS orders,
               sum(o.product_revenue)                                AS revenue,
               sum(o.gmv)                                            AS gmv,
               sum(o.freight_revenue)                                AS freight,
               sum(o.item_lines)                                     AS items,
               count(*) FILTER (WHERE o.is_late)                     AS late_orders,
               count(*) FILTER (WHERE o.is_late IS NOT NULL)          AS delivered_orders,
               sum(o.review_score)                                   AS review_sum,
               count(o.review_score)                                 AS review_n
        FROM warehouse.fact_orders o
        JOIN warehouse.dim_date d ON d.date_key = o.date_key
        LEFT JOIN LATERAL (
            SELECT category_en FROM warehouse.fact_order_items i
            WHERE i.order_id = o.order_id ORDER BY price DESC LIMIT 1
        ) c ON true
        WHERE o.purchase_ts >= TIMESTAMP '2017-01-01'
          AND o.purchase_ts <  TIMESTAMP '2018-09-01'
        GROUP BY 1, 2, 3, 4
        ORDER BY 4
    """)
    cube["state"] = cube["state"].fillna("unknown")

    kpis = q("SELECT * FROM marts.mart_executive_kpis").iloc[0].to_dict()
    cohorts = q("SELECT * FROM marts.mart_cohort_retention ORDER BY cohort, month_offset")
    segments = q("SELECT * FROM marts.mart_customer_rfm")
    seg_summary = (segments.groupby("segment")
                   .agg(customers=("customer_key", "count"), revenue=("monetary", "sum"))
                   .reset_index().sort_values("revenue", ascending=False))
    products = q("""SELECT product_key, category_en, revenue, units_sold, orders,
                           avg_review_score, late_rate_pct, revenue_rank, cumulative_revenue_pct
                    FROM marts.mart_product_performance ORDER BY revenue_rank LIMIT 40""")
    sellers = q("""SELECT * FROM marts.mart_seller_performance ORDER BY revenue_rank LIMIT 15""")
    finance = q("SELECT * FROM marts.mart_financial_monthly ORDER BY month")
    channels = q("SELECT * FROM marts.mart_channel_performance ORDER BY roas DESC")
    states = q("SELECT * FROM marts.mart_state_performance ORDER BY revenue DESC")
    delivery_reviews = q("SELECT * FROM marts.mart_delivery_vs_reviews ORDER BY delivery_outcome")
    status = q("SELECT * FROM marts.mart_order_status ORDER BY orders DESC")
    demand = q("SELECT * FROM marts.mart_demand_series ORDER BY week_start")
    demand_scores = pd.read_csv(ROOT / "models" / "demand_prediction" / "demand_forecast_scores.csv") \
        if (ROOT / "models" / "demand_prediction" / "demand_forecast_scores.csv").exists() else pd.DataFrame()
    holdout = pd.read_csv(ROOT / "models" / "sales_forecasting" / "holdout_predictions.csv") \
        if (ROOT / "models" / "sales_forecasting" / "holdout_predictions.csv").exists() else pd.DataFrame()
    registry = json.loads((ROOT / "models" / "registry.json").read_text()) \
        if (ROOT / "models" / "registry.json").exists() else {"models": []}
    risk_scores = pd.read_csv(ROOT / "models" / "delivery_risk" / "test_scores.csv") \
        if (ROOT / "models" / "delivery_risk" / "test_scores.csv").exists() else pd.DataFrame()

    def records(df: pd.DataFrame) -> list[dict]:
        return json.loads(df.to_json(orient="records", date_format="iso"))

    risk_summary = {}
    if not risk_scores.empty:
        top = risk_scores.sort_values("proba", ascending=False).head(int(len(risk_scores) * 0.1))
        risk_summary = {
            "orders_scored": int(len(risk_scores)),
            "flagged": int(len(top)),
            "precision_pct": round(100 * float(top["actual"].mean()), 1),
            "recall_pct": round(100 * float(top["actual"].sum() / risk_scores["actual"].sum()), 1),
            "base_rate_pct": round(100 * float(risk_scores["actual"].mean()), 2),
            "by_state": records(
                risk_scores.groupby("customer_state")
                .agg(orders=("order_id", "count"), late=("actual", "sum"),
                     mean_score=("proba", "mean"))
                .reset_index().sort_values("late", ascending=False).head(12)),
            "flagged_by_state": records(
                risk_scores.assign(flag=risk_scores["proba"] >= risk_scores["proba"].quantile(0.9))
                .query("flag == True")
                .groupby("customer_state")
                .agg(flagged=("order_id", "count"), late_caught=("actual", "sum"))
                .reset_index().sort_values("late_caught", ascending=False).head(12)),
        }

    return {
        "generated": date.today().isoformat(),
        "kpis": {k: (None if pd.isna(v) else v) for k, v in kpis.items()},
        "cube": records(cube),
        "months": sorted(cube["month"].unique().tolist()),
        "states": sorted(cube["state"].unique().tolist()),
        "categories": sorted(cube["category"].unique().tolist()),
        "cohorts": records(cohorts),
        "segments": records(seg_summary),
        "products": records(products),
        "sellers": records(sellers),
        "finance": records(finance),
        "channels": records(channels),
        "states_detail": records(states),
        "delivery_reviews": records(delivery_reviews),
        "status": records(status),
        "demand": records(demand.groupby(["category_en", "week_start"], as_index=False)["units"].sum()),
        "demand_scores": records(demand_scores),
        "holdout": records(holdout),
        "registry": registry,
        "risk": risk_summary,
    }


HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Aurora Commerce Group · ENTERPRISE 360</title>
<script src="https://cdn.plot.ly/plotly-2.32.0.min.js" charset="utf-8"></script>
<style>
  :root{
    --navy:#0b2b33; --deep:#123c46; --emerald:#0f9d76; --teal:#14b8a6;
    --gold:#c9a227; --red:#b3423f; --ivory:#faf8f3; --slate:#5b6b73;
    --line:#e6e1d6; --white:#fff;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--ivory);color:var(--navy);
       font-family:Inter,"Segoe UI",system-ui,-apple-system,sans-serif;font-size:14px}
  header{background:var(--navy);color:#fff;padding:14px 26px;display:flex;
         align-items:center;justify-content:space-between;gap:18px;flex-wrap:wrap}
  .brand{display:flex;align-items:center;gap:12px}
  .mark{width:34px;height:34px;border-radius:8px;background:linear-gradient(135deg,var(--emerald),var(--teal));
        display:grid;place-items:center;font-weight:700;font-size:15px;color:#052b26}
  .brand h1{font-size:1rem;margin:0;letter-spacing:.06em;font-weight:700}
  .brand p{margin:2px 0 0;font-size:.72rem;color:#9fc3bd;letter-spacing:.12em;text-transform:uppercase}
  header .meta{font-size:.72rem;color:#9fc3bd;text-align:right;line-height:1.5}
  nav{background:var(--white);border-bottom:1px solid var(--line);padding:0 26px;
      display:flex;gap:2px;overflow-x:auto;position:sticky;top:0;z-index:20}
  nav button{background:none;border:none;border-bottom:3px solid transparent;padding:13px 14px;
             font:inherit;font-size:.82rem;color:var(--slate);cursor:pointer;white-space:nowrap}
  nav button:hover{color:var(--navy)}
  nav button.active{color:var(--navy);font-weight:600;border-bottom-color:var(--emerald)}
  .filters{background:var(--white);border-bottom:1px solid var(--line);padding:10px 26px;
           display:flex;gap:18px;align-items:end;flex-wrap:wrap}
  .filters label{display:flex;flex-direction:column;font-size:.66rem;letter-spacing:.1em;
                 text-transform:uppercase;color:var(--slate);gap:4px}
  select{font:inherit;font-size:.82rem;padding:6px 8px;border:1px solid var(--line);
         border-radius:6px;background:#fff;color:var(--navy);min-width:150px}
  .reset{margin-left:auto;background:var(--navy);color:#fff;border:none;border-radius:6px;
         padding:8px 14px;font:inherit;font-size:.78rem;cursor:pointer}
  main{padding:22px 26px 60px;max-width:1560px;margin:0 auto}
  section{display:none} section.active{display:block}
  h2{font-size:1.1rem;margin:0 0 4px}
  .sub{color:var(--slate);font-size:.82rem;margin:0 0 16px}
  .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:18px}
  .kpi{background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px}
  .kpi .label{font-size:.66rem;letter-spacing:.1em;text-transform:uppercase;color:var(--slate)}
  .kpi .value{font-size:1.45rem;font-weight:700;margin-top:3px}
  .kpi .note{font-size:.7rem;color:var(--slate)}
  .grid{display:grid;gap:14px}
  .g2{grid-template-columns:repeat(auto-fit,minmax(560px,1fr))}
  .g3{grid-template-columns:repeat(auto-fit,minmax(320px,1fr))}
  .card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 14px 6px;
        position:relative}
  .card h3{font-size:.86rem;margin:0 0 2px;font-weight:600}
  .card .hint{font-size:.7rem;color:var(--slate);margin:0 0 6px}
  .card .dl{position:absolute;top:10px;right:12px;font-size:.68rem;color:var(--emerald);
            cursor:pointer;text-decoration:none;border:1px solid var(--line);border-radius:5px;
            padding:2px 7px;background:#fff}
  .card .dl:hover{background:var(--ivory)}
  .chart{height:300px}
  .chart.tall{height:400px}
  .insight{background:#fff;border-left:3px solid var(--emerald);border-radius:4px;
           padding:10px 14px;font-size:.83rem;margin:14px 0;color:#2c3f46}
  .warn{background:#fdf6e6;border-left:3px solid var(--gold);border-radius:4px;
        padding:10px 14px;font-size:.82rem;margin:10px 0;color:#5b4a1c}
  table{width:100%;border-collapse:collapse;font-size:.78rem;background:#fff}
  th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}
  th{font-size:.66rem;text-transform:uppercase;letter-spacing:.08em;color:var(--slate)}
  td.num{text-align:right;font-variant-numeric:tabular-nums}
  .badge{display:inline-block;font-size:.66rem;padding:2px 7px;border-radius:999px;
         background:#e8f5f0;color:#0b6b52;letter-spacing:.04em}
  .badge.warnb{background:#fdf1d6;color:#7a5a10}
  footer{color:var(--slate);font-size:.72rem;border-top:1px solid var(--line);
         margin:26px 26px 0;padding:14px 0 40px;max-width:1560px}
  @media print{nav,.filters,.reset,.dl{display:none}section{display:block!important}}
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="mark">A</div>
    <div>
      <h1>AURORA COMMERCE GROUP</h1>
      <p>Enterprise 360 · Business Intelligence Platform</p>
    </div>
  </div>
  <div class="meta">
    Olist marketplace · 99,441 orders · Jan 2017 – Aug 2018<br>
    Revenue, delivery, customers and products are real · cost, marketing and returns are synthetic
  </div>
</header>

<nav id="nav"></nav>

<div class="filters">
  <label>Year<select id="f-year"><option value="all">All years</option></select></label>
  <label>Customer state<select id="f-state"><option value="all">All states</option></select></label>
  <label>Category<select id="f-cat"><option value="all">All categories</option></select></label>
  <button class="reset" id="reset">Reset filters</button>
</div>

<main id="main"></main>
<footer>
  Aurora Commerce Group is a fictional company frame around the real public Olist dataset.
  Cost, marketing spend and returns are synthetic extensions generated by a seeded script
  (<code>src/ingestion/generate_synthetic.py</code>) and labelled wherever they appear.
  ENTERPRISE 360 V2 · generated <span id="gen"></span>.
</footer>

<script>
const DATA = __DATA__;
const C = {navy:'#0b2b33', deep:'#123c46', emerald:'#0f9d76', teal:'#14b8a6',
           gold:'#c9a227', red:'#b3423f', ivory:'#faf8f3', slate:'#5b6b73', line:'#e6e1d6'};
const FONT = 'Inter, Segoe UI, system-ui, sans-serif';

const LAYOUT = (title, height=300, opts={}) => Object.assign({
  title:{text:title, font:{size:13, color:C.navy}, x:0.01, xanchor:'left'},
  paper_bgcolor:'rgba(0,0,0,0)', plot_bgcolor:'rgba(0,0,0,0)',
  font:{family:FONT, size:11, color:C.navy},
  margin:{l:54, r:16, t:38, b:42}, height:height,
  hoverlabel:{bgcolor:'#fff', font:{size:11, color:C.navy}},
  xaxis:{gridcolor:'#efeae0', zeroline:false},
  yaxis:{gridcolor:'#efeae0', zeroline:false},
  showlegend:false,
  legend:{orientation:'h', y:-0.2, x:0, font:{size:10}}
}, opts);

const CONFIG = {displayModeBar:false, responsive:true};

const money = v => 'R$' + (Math.abs(v)>=1e6 ? (v/1e6).toFixed(2)+'M'
              : Math.abs(v)>=1e3 ? (v/1e3).toFixed(0)+'k' : v.toFixed(0));
const num = v => v.toLocaleString('en-US');

// ---------- state ----------
const state = {year:'all', state:'all', cat:'all'};

function filtered(){
  return DATA.cube.filter(r =>
    (state.year==='all' || String(r.year)===state.year) &&
    (state.state==='all' || r.state===state.state) &&
    (state.cat==='all' || r.category===state.cat));
}

function agg(rows, key){
  const map = new Map();
  rows.forEach(r=>{
    const k = key(r);
    if(!map.has(k)) map.set(k,{key:k, orders:0, revenue:0, gmv:0, freight:0, items:0,
                               late:0, delivered:0, review_sum:0, review_n:0});
    const o = map.get(k);
    o.orders+=r.orders; o.revenue+=r.revenue; o.gmv+=r.gmv; o.freight+=r.freight;
    o.items+=r.items; o.late+=r.late_orders; o.delivered+=r.delivered_orders;
    o.review_sum+=r.review_sum||0; o.review_n+=r.review_n||0;
  });
  return [...map.values()].map(o=>({
    ...o,
    aov:o.orders?o.revenue/o.orders:0,
    late_pct:o.delivered?100*o.late/o.delivered:null,
    review:o.review_n?o.review_sum/o.review_n:null
  }));
}

function csvDownload(name, rows){
  if(!rows.length) return;
  const keys = Object.keys(rows[0]);
  const body = [keys.join(',')].concat(rows.map(r=>keys.map(k=>{
    const v = r[k]; return typeof v==='string' && v.includes(',') ? '"'+v+'"' : v;
  }).join(','))).join('\n');
  const blob = new Blob([body], {type:'text/csv'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob); a.download = name + '.csv'; a.click();
}

// ---------- chart helpers ----------
function draw(id, traces, layout, config){
  Plotly.react(document.getElementById(id), traces, layout, config||CONFIG);
}

function kpiCards(rows){
  const t = rows.reduce((a,r)=>({
    orders:a.orders+r.orders, revenue:a.revenue+r.revenue, gmv:a.gmv+r.gmv,
    items:a.items+r.items, late:a.late+(r.late_orders||0), delivered:a.delivered+(r.delivered_orders||0),
    review_sum:a.review_sum+(r.review_sum||0), review_n:a.review_n+(r.review_n||0)
  }), {orders:0,revenue:0,gmv:0,items:0,late:0,delivered:0,review_sum:0,review_n:0});
  const late = t.delivered ? 100*t.late/t.delivered : 0;
  const review = t.review_n ? t.review_sum/t.review_n : 0;
  const cards = [
    ['Product revenue', money(t.revenue), num(t.orders)+' orders'],
    ['Orders', num(t.orders), 'one row per order'],
    ['Items sold', num(t.items), 'order lines'],
    ['Avg order value', 'R$'+Math.round(t.revenue/Math.max(t.orders,1)).toLocaleString(), 'item price only'],
    ['Late deliveries', late.toFixed(1)+'%', 'of delivered orders'],
    ['Avg review', review.toFixed(2), 'out of 5'],
    ['GMV', money(t.gmv), 'revenue + freight'],
    ['Freight share', (100*t.gmv?(100*(t.gmv-t.revenue)/t.gmv):0).toFixed(1)+'%', 'of GMV'],
  ];
  return '<div class="kpis">' + cards.map(([l,v,n])=>
    `<div class="kpi"><div class="label">${l}</div><div class="value">${v}</div>
     <div class="note">${n}</div></div>`).join('') + '</div>';
}

function table(rows, cols, name){
  const head = cols.map(c=>`<th>${c.label}</th>`).join('');
  const body = rows.map(r=>'<tr>' + cols.map(c=>{
    const v = r[c.key];
    const shown = c.fmt ? c.fmt(v) : (typeof v==='number' ? (Number.isInteger(v)?num(v):v.toFixed(2)) : v);
    return `<td class="${c.num?'num':''}">${shown==null?'—':shown}</td>`;
  }).join('') + '</tr>').join('');
  return `<div class="card" style="padding:0;overflow:auto"><table><thead><tr>${head}</tr></thead>
          <tbody>${body}</tbody></table></div>`;
}

// ---------- pages ----------
const PAGES = [
  ['Executive','exec'], ['Sales','sales'], ['Customers','customers'], ['Products','products'],
  ['Finance','finance'], ['Supply chain','supply'], ['Geography','geo'],
  ['Predictive','predict'], ['Models','models']
];

const MAIN = document.getElementById('main');
MAIN.innerHTML = `
<section id="exec" class="active">
  <h2>Executive command centre</h2>
  <p class="sub">Filtered view. Headline KPIs, trend and mix follow the filters above.</p>
  <div id="exec-kpis"></div>
  <div class="grid g2">
    <div class="card"><h3>Monthly revenue</h3><p class="hint">Product revenue, item price only</p>
      <a class="dl" onclick="csvDownload('monthly_revenue', window.__monthly||[])">CSV</a>
      <div id="c-rev" class="chart"></div></div>
    <div class="card"><h3>Revenue by category</h3><p class="hint">Top 10 in the current filter</p>
      <div id="c-cat" class="chart"></div></div>
    <div class="card"><h3>Late delivery rate by month</h3><p class="hint">Delivered orders only</p>
      <div id="c-late" class="chart"></div></div>
    <div class="card"><h3>Review score by month</h3><p class="hint">Average of 1–5 scores</p>
      <div id="c-review" class="chart"></div></div>
  </div>
  <div class="insight" id="exec-insight"></div>
  <div class="grid g2">
    <div class="card"><h3>Top states in view</h3><p class="hint">Revenue, late rate, delivery days</p>
      <div id="t-states"></div></div>
    <div class="card"><h3>Order status mix</h3><p class="hint">Full portfolio (not filter-aware)</p>
      <div id="c-status" class="chart"></div></div>
  </div>
</section>

<section id="sales">
  <h2>Sales performance</h2>
  <p class="sub">Growth, seasonality and mix. All charts follow the filters.</p>
  <div id="sales-kpis"></div>
  <div class="grid g2">
    <div class="card"><h3>Revenue and orders</h3><p class="hint">Bars: revenue · line: orders</p>
      <div id="c-sales-trend" class="chart tall"></div></div>
    <div class="card"><h3>Average order value</h3><p class="hint">Monthly</p>
      <div id="c-aov" class="chart tall"></div></div>
    <div class="card"><h3>Category revenue vs late rate</h3><p class="hint">Bubble = orders</p>
      <div id="c-cat-scatter" class="chart"></div></div>
    <div class="card"><h3>Month-over-month growth</h3><p class="hint">%</p>
      <div id="c-mom" class="chart"></div></div>
  </div>
</section>

<section id="customers">
  <h2>Customer intelligence</h2>
  <p class="sub">Cohorts and segments are full-portfolio views: a cohort cannot be recomputed
     inside a single state/category filter without inventing members.</p>
  <div class="grid g2">
    <div class="card"><h3>Cohort retention</h3><p class="hint">% of a cohort ordering again, by month offset</p>
      <div id="c-cohort" class="chart tall"></div></div>
    <div class="card"><h3>RFM segments</h3><p class="hint">Revenue share by rule-based segment</p>
      <div id="c-segments" class="chart tall"></div></div>
  </div>
  <div class="insight">97% of customers buy once. Month-1 retention is about 0.3% in every cohort:
     this is an acquisition business with no repeat mechanic, not a leaky funnel.</div>
  <div id="t-segments"></div>
</section>

<section id="products">
  <h2>Product intelligence</h2>
  <p class="sub">Pareto concentration and quality. Full-portfolio view.</p>
  <div class="grid g2">
    <div class="card"><h3>Pareto curve</h3><p class="hint">Top 40 SKUs vs cumulative revenue</p>
      <div id="c-pareto" class="chart tall"></div></div>
    <div class="card"><h3>Revenue vs satisfaction</h3><p class="hint">Top 40 SKUs</p>
      <div id="c-prod-scatter" class="chart tall"></div></div>
  </div>
  <div id="t-products"></div>
</section>

<section id="finance">
  <h2>Financial performance</h2>
  <div class="warn"><b>Synthetic figures.</b> Unit costs, marketing spend and returns do not exist in
     the Olist dataset. They are simulated with a seeded script and labelled. Revenue and freight are
     real; margins and ROAS are assumptions, not company results.</div>
  <div class="grid g2">
    <div class="card"><h3>Revenue, gross profit, contribution</h3><p class="hint">Monthly, synthetic costs</p>
      <div id="c-fin" class="chart tall"></div></div>
    <div class="card"><h3>ROAS by channel</h3><p class="hint">Synthetic spend and attribution</p>
      <div id="c-roas" class="chart tall"></div></div>
  </div>
  <div id="t-fin"></div>
</section>

<section id="supply">
  <h2>Supply chain</h2>
  <p class="sub">Where delivery breaks. State detail follows the filters.</p>
  <div class="grid g2">
    <div class="card"><h3>Late rate by state</h3><p class="hint">Delivered orders, states with 100+ orders</p>
      <div id="c-state-late" class="chart tall"></div></div>
    <div class="card"><h3>Satisfaction vs delivery outcome</h3><p class="hint">Late vs on time</p>
      <div id="c-dv" class="chart tall"></div></div>
  </div>
  <div class="insight">Late orders average 2.57/5 against 4.29/5 on time. 54% of late orders score 1–2.
     The promised date is padded by about 12 days on average, so part of the 8.1% late rate is
     bought with an uncompetitive promise.</div>
  <div id="t-supply"></div>
</section>

<section id="geo">
  <h2>Geographic intelligence</h2>
  <p class="sub">Revenue and service by state. Full-portfolio view.</p>
  <div class="grid g2">
    <div class="card"><h3>Revenue by state</h3><p class="hint">Top 15</p>
      <div id="c-geo-rev" class="chart tall"></div></div>
    <div class="card"><h3>Delivery days vs late rate</h3><p class="hint">Bubble = revenue</p>
      <div id="c-geo-risk" class="chart tall"></div></div>
  </div>
  <div id="t-geo"></div>
</section>

<section id="predict">
  <h2>Predictive analytics</h2>
  <p class="sub">Out-of-time model output, not live scoring. Every number comes from
     <code>models/&lt;area&gt;/metrics.json</code>.</p>
  <div id="predict-kpis"></div>
  <div class="grid g2">
    <div class="card"><h3>Delivery risk: late orders caught by state</h3>
      <p class="hint">Riskiest 10% flagged on the holdout</p>
      <div id="c-risk-state" class="chart tall"></div></div>
    <div class="card"><h3>Revenue forecast vs actual</h3><p class="hint">Final 12 weeks</p>
      <div id="c-forecast" class="chart tall"></div></div>
  </div>
  <div id="t-models"></div>
</section>

<section id="models">
  <h2>Model registry</h2>
  <p class="sub">What is in production, what is experimental, and what the validation said.</p>
  <div id="t-registry"></div>
  <div class="insight">The delivery-risk model is in production (ROC AUC 0.737, 3.1x lift in the top
     decile). Repeat propensity and customer value are experimental: neither beat their honest
     baselines by enough to change a decision. The sales forecaster that ships is a 4-week mean,
     because the gradient-boosting model lost the rolling-origin comparison.</div>
</section>
`;

document.getElementById('gen').textContent = DATA.generated;

// ---------- nav ----------
const NAV = document.getElementById('nav');
PAGES.forEach(([label,id],i)=>{
  const b = document.createElement('button');
  b.textContent = label; b.dataset.target = id; if(i===0) b.classList.add('active');
  b.onclick = ()=>{
    document.querySelectorAll('nav button').forEach(x=>x.classList.remove('active'));
    document.querySelectorAll('main section').forEach(x=>x.classList.remove('active'));
    b.classList.add('active');
    document.getElementById(id).classList.add('active');
    render();
  };
  NAV.appendChild(b);
});

// ---------- filters ----------
const selYear = document.getElementById('f-year');
const selState = document.getElementById('f-state');
const selCat = document.getElementById('f-cat');
DATA.states.forEach(s=>selState.add(new Option(s,s)));
DATA.categories.forEach(c=>selCat.add(new Option(c,c)));
DATA.cube.map(r=>r.year).filter((v,i,a)=>a.indexOf(v)===i).sort()
  .forEach(y=>selYear.add(new Option(y,y)));
[selYear,selState,selCat].forEach(s=>s.onchange=()=>{
  state.year=selYear.value; state.state=selState.value; state.cat=selCat.value; render();
});
document.getElementById('reset').onclick=()=>{
  selYear.value='all'; selState.value='all'; selCat.value='all';
  state.year='all'; state.state='all'; state.cat='all'; render();
};

// ---------- render ----------
function render(){
  const rows = filtered();
  const byMonth = agg(rows, r=>r.month).sort((a,b)=>a.key<b.key?-1:1);
  const byCat = agg(rows, r=>r.category).sort((a,b)=>b.revenue-a.revenue);
  const byState = agg(rows, r=>r.state).sort((a,b)=>b.revenue-a.revenue);

  // Executive
  document.getElementById('exec-kpis').innerHTML = kpiCards(rows);
  window.__monthly = byMonth;
  draw('c-rev', [{x:byMonth.map(r=>r.key), y:byMonth.map(r=>r.revenue), type:'scatter',
    mode:'lines', line:{color:C.emerald, width:3}, fill:'tozeroy',
    fillcolor:'rgba(15,157,118,0.10)', hovertemplate:'%{x}<br>R$%{y:,.0f}<extra></extra>'}],
    LAYOUT('', 300, {yaxis:{tickprefix:'R$', tickformat:'~s', gridcolor:'#efeae0'}}));
  const topCats = byCat.slice(0,10).reverse();
  draw('c-cat', [{x:topCats.map(r=>r.revenue), y:topCats.map(r=>r.key), type:'bar',
    orientation:'h', marker:{color:C.teal}, hovertemplate:'%{y}<br>R$%{x:,.0f}<extra></extra>'}],
    LAYOUT('', 300, {xaxis:{tickprefix:'R$', tickformat:'~s', gridcolor:'#efeae0'}, margin:{l:130}}));
  draw('c-late', [{x:byMonth.map(r=>r.key), y:byMonth.map(r=>r.late_pct), type:'bar',
    marker:{color:C.red}, hovertemplate:'%{x}<br>%{y:.1f}% late<extra></extra>'}],
    LAYOUT('', 300, {yaxis:{ticksuffix:'%', gridcolor:'#efeae0'}}));
  draw('c-review', [{x:byMonth.map(r=>r.key), y:byMonth.map(r=>r.review), type:'scatter',
    mode:'lines+markers', line:{color:C.gold, width:2.5},
    hovertemplate:'%{x}<br>%{y:.2f}/5<extra></extra>'}],
    LAYOUT('', 300, {yaxis:{range:[3,5], gridcolor:'#efeae0'}}));

  const totalRev = byMonth.reduce((a,r)=>a+r.revenue,0);
  const last = byMonth[byMonth.length-1], first = byMonth[0];
  document.getElementById('exec-insight').innerHTML =
    `<b>What the numbers say.</b> ${money(totalRev)} of product revenue in view across
     ${byMonth.length} months. Revenue moved from ${money(first?first.revenue:0)} in
     ${first?first.key:''} to ${money(last?last.revenue:0)} in ${last?last.key:''}.
     Late delivery in view is ${(byMonth.reduce((a,r)=>a+r.late,0)/Math.max(byMonth.reduce((a,r)=>a+r.delivered,0),1)*100).toFixed(1)}%
     and the average review is
     ${(byMonth.reduce((a,r)=>a+r.review_sum,0)/Math.max(byMonth.reduce((a,r)=>a+r.review_n,0),1)).toFixed(2)}/5.
     Growth is bought: only 3.1% of customers ever order twice.`;

  document.getElementById('t-states').innerHTML = table(byState.slice(0,8), [
    {key:'key', label:'State'}, {key:'revenue', label:'Revenue', num:true, fmt:money},
    {key:'orders', label:'Orders', num:true, fmt:num},
    {key:'late_pct', label:'Late %', num:true, fmt:v=>v==null?'—':v.toFixed(1)},
    {key:'review', label:'Review', num:true, fmt:v=>v==null?'—':v.toFixed(2)}
  ]);
  draw('c-status', [{labels:DATA.status.map(r=>r.order_status),
    values:DATA.status.map(r=>r.orders), type:'pie', hole:0.55,
    marker:{colors:[C.emerald,C.teal,C.gold,'#7c9aa3',C.red,'#d9b26f','#4c7a85','#e0d8c4']},
    textinfo:'percent', hovertemplate:'%{label}: %{value:,}<extra></extra>'}],
    LAYOUT('', 300, {showlegend:true, legend:{orientation:'v', x:1, y:0.5}}));

  // Sales
  document.getElementById('sales-kpis').innerHTML = kpiCards(rows);
  draw('c-sales-trend', [
    {x:byMonth.map(r=>r.key), y:byMonth.map(r=>r.revenue), type:'bar', name:'Revenue',
     marker:{color:C.teal}, hovertemplate:'%{x}<br>R$%{y:,.0f}<extra></extra>'},
    {x:byMonth.map(r=>r.key), y:byMonth.map(r=>r.orders), type:'scatter', mode:'lines',
     name:'Orders', yaxis:'y2', line:{color:C.navy, width:2.5},
     hovertemplate:'%{x}<br>%{y:,} orders<extra></extra>'}
  ], LAYOUT('', 400, {showlegend:true,
      yaxis:{tickprefix:'R$', tickformat:'~s', gridcolor:'#efeae0'},
      yaxis2:{overlaying:'y', side:'right', showgrid:false}}));
  draw('c-aov', [{x:byMonth.map(r=>r.key), y:byMonth.map(r=>r.aov), type:'scatter',
    mode:'lines+markers', line:{color:C.emerald, width:2.5},
    hovertemplate:'%{x}<br>R$%{y:,.0f}<extra></extra>'}],
    LAYOUT('', 400, {yaxis:{tickprefix:'R$', gridcolor:'#efeae0'}}));
  draw('c-cat-scatter', [{
    x:byCat.slice(0,25).map(r=>r.revenue), y:byCat.slice(0,25).map(r=>r.late_pct),
    text:byCat.slice(0,25).map(r=>r.key), mode:'markers',
    marker:{size:byCat.slice(0,25).map(r=>Math.max(6, Math.sqrt(r.orders))), color:C.teal,
            opacity:0.75, line:{color:C.navy, width:1}},
    hovertemplate:'%{text}<br>R$%{x:,.0f}<br>%{y:.1f}% late<extra></extra>'}],
    LAYOUT('', 300, {xaxis:{type:'log', gridcolor:'#efeae0'}, yaxis:{ticksuffix:'%'}}));
  const mom = byMonth.map((r,i)=> i===0||!byMonth[i-1].revenue ? null :
    100*(r.revenue-byMonth[i-1].revenue)/byMonth[i-1].revenue);
  draw('c-mom', [{x:byMonth.map(r=>r.key), y:mom, type:'bar',
    marker:{color:mom.map(v=>v>=0?C.emerald:C.red)},
    hovertemplate:'%{x}<br>%{y:.1f}%<extra></extra>'}],
    LAYOUT('', 300, {yaxis:{ticksuffix:'%', gridcolor:'#efeae0'}}));

  // Customers
  const cohorts = [...new Set(DATA.cohorts.map(r=>r.cohort))];
  const offsets = [...new Set(DATA.cohorts.map(r=>r.month_offset))].sort((a,b)=>a-b);
  const z = cohorts.map(c=>offsets.map(o=>{
    const hit = DATA.cohorts.find(r=>r.cohort===c && r.month_offset===o);
    return hit ? hit.retention_pct : null;
  }));
  draw('c-cohort', [{z:z, x:offsets.map(o=>'M'+o), y:cohorts, type:'heatmap',
    colorscale:[[0,'#f7f5ee'],[1,C.emerald]], zmin:0, zmax:3,
    hovertemplate:'cohort %{y} · %{x}<br>%{z:.2f}%<extra></extra>'}],
    LAYOUT('', 400, {margin:{l:70, r:10, t:10, b:40}}));
  draw('c-segments', [{x:DATA.segments.map(r=>r.revenue), y:DATA.segments.map(r=>r.segment),
    type:'bar', orientation:'h', marker:{color:C.gold},
    hovertemplate:'%{y}<br>R$%{x:,.0f}<extra></extra>'}],
    LAYOUT('', 400, {xaxis:{tickprefix:'R$', tickformat:'~s'}, margin:{l:150}}));
  const segTotal = DATA.segments.reduce((a,r)=>a+r.revenue,0);
  document.getElementById('t-segments').innerHTML = table(
    DATA.segments.map(r=>({...r, share:100*r.revenue/segTotal})),
    [{key:'segment',label:'Segment'},{key:'customers',label:'Customers',num:true,fmt:num},
     {key:'revenue',label:'Revenue',num:true,fmt:money},
     {key:'share',label:'Share %',num:true,fmt:v=>v.toFixed(1)}]);

  // Products
  const prods = DATA.products;
  draw('c-pareto', [
    {x:prods.map((_,i)=>i+1), y:prods.map(r=>r.revenue), type:'bar', name:'Revenue',
     marker:{color:C.teal}},
    {x:prods.map((_,i)=>i+1), y:prods.map(r=>r.cumulative_revenue_pct), type:'scatter',
     mode:'lines', name:'Cumulative %', yaxis:'y2', line:{color:C.gold, width:2.5}}
  ], LAYOUT('', 400, {showlegend:true, yaxis:{tickprefix:'R$', tickformat:'~s'},
      yaxis2:{overlaying:'y', side:'right', range:[0,100], showgrid:false}}));
  draw('c-prod-scatter', [{
    x:prods.map(r=>r.revenue), y:prods.map(r=>r.avg_review_score), text:prods.map(r=>r.category_en),
    mode:'markers', marker:{size:prods.map(r=>Math.max(6, Math.sqrt(r.units_sold))),
    color:C.emerald, opacity:0.7, line:{color:C.navy, width:1}},
    hovertemplate:'%{text}<br>R$%{x:,.0f}<br>%{y:.2f}/5<extra></extra>'}],
    LAYOUT('', 400, {xaxis:{type:'log', tickprefix:'R$', tickformat:'~s'},
                     yaxis:{range:[3,5]}}));
  document.getElementById('t-products').innerHTML = table(prods.slice(0,15), [
    {key:'product_key',label:'Product',fmt:v=>v.slice(0,10)+'…'},
    {key:'category_en',label:'Category'},
    {key:'revenue',label:'Revenue',num:true,fmt:money},
    {key:'units_sold',label:'Units',num:true,fmt:num},
    {key:'avg_review_score',label:'Review',num:true,fmt:v=>v==null?'—':v.toFixed(2)},
    {key:'late_rate_pct',label:'Late %',num:true,fmt:v=>v==null?'—':v.toFixed(1)}]);

  // Finance
  draw('c-fin', [
    {x:DATA.finance.map(r=>r.year_month), y:DATA.finance.map(r=>r.revenue), type:'bar',
     name:'Revenue', marker:{color:C.teal}},
    {x:DATA.finance.map(r=>r.year_month), y:DATA.finance.map(r=>r.gross_profit), type:'scatter',
     mode:'lines', name:'Gross profit', line:{color:C.emerald, width:3}},
    {x:DATA.finance.map(r=>r.year_month), y:DATA.finance.map(r=>r.contribution_margin),
     type:'scatter', mode:'lines', name:'Contribution',
     line:{color:C.gold, width:2, dash:'dot'}}
  ], LAYOUT('', 400, {showlegend:true, yaxis:{tickprefix:'R$', tickformat:'~s'}}));
  draw('c-roas', [{x:DATA.channels.map(r=>r.channel), y:DATA.channels.map(r=>r.roas), type:'bar',
    marker:{color:C.gold}, hovertemplate:'%{x}<br>ROAS %{y:.2f}<extra></extra>'}],
    LAYOUT('', 400, {yaxis:{gridcolor:'#efeae0'}}));
  document.getElementById('t-fin').innerHTML = table(DATA.finance.slice(-8), [
    {key:'year_month',label:'Month'},{key:'revenue',label:'Revenue',num:true,fmt:money},
    {key:'gross_profit',label:'Gross profit',num:true,fmt:money},
    {key:'gross_margin_pct',label:'Margin %',num:true,fmt:v=>v.toFixed(1)},
    {key:'marketing_spend_synthetic',label:'Marketing',num:true,fmt:money},
    {key:'contribution_margin_pct',label:'Contribution %',num:true,fmt:v=>v.toFixed(1)}]);

  // Supply chain
  const st = byState.filter(r=>r.orders>=100).sort((a,b)=>b.late_pct-a.late_pct).slice(0,15);
  draw('c-state-late', [{x:st.map(r=>r.key), y:st.map(r=>r.late_pct), type:'bar',
    marker:{color:st.map(r=>r.late_pct>12?C.red:C.emerald)},
    hovertemplate:'%{x}<br>%{y:.1f}% late<extra></extra>'}],
    LAYOUT('', 400, {yaxis:{ticksuffix:'%', gridcolor:'#efeae0'}}));
  draw('c-dv', [{x:DATA.delivery_reviews.map(r=>r.delivery_outcome),
    y:DATA.delivery_reviews.map(r=>r.avg_review_score), type:'bar',
    marker:{color:[C.red, C.emerald]}, text:DATA.delivery_reviews.map(r=>r.avg_review_score.toFixed(2)),
    textposition:'outside', hovertemplate:'%{x}<br>%{y:.2f}/5<extra></extra>'}],
    LAYOUT('', 400, {yaxis:{range:[0,5.6], gridcolor:'#efeae0'}}));
  document.getElementById('t-supply').innerHTML = table(byState.slice(0,10), [
    {key:'key',label:'State'},{key:'orders',label:'Orders',num:true,fmt:num},
    {key:'late_pct',label:'Late %',num:true,fmt:v=>v==null?'—':v.toFixed(1)},
    {key:'review',label:'Avg review',num:true,fmt:v=>v==null?'—':v.toFixed(2)},
    {key:'revenue',label:'Revenue',num:true,fmt:money}]);

  // Geography
  const geo = DATA.states_detail.slice(0,15);
  draw('c-geo-rev', [{x:geo.map(r=>r.state), y:geo.map(r=>r.revenue), type:'bar',
    marker:{color:C.teal}, hovertemplate:'%{x}<br>R$%{y:,.0f}<extra></extra>'}],
    LAYOUT('', 400, {yaxis:{tickprefix:'R$', tickformat:'~s'}}));
  draw('c-geo-risk', [{
    x:DATA.states_detail.map(r=>r.avg_delivery_days), y:DATA.states_detail.map(r=>r.late_rate_pct),
    text:DATA.states_detail.map(r=>r.state), mode:'markers+text', textposition:'top center',
    textfont:{size:9, color:C.slate},
    marker:{size:DATA.states_detail.map(r=>Math.max(7, Math.sqrt(r.revenue_share_pct)*14)),
            color:C.teal, opacity:0.7, line:{color:C.navy, width:1}},
    hovertemplate:'%{text}<br>%{x:.1f} days<br>%{y:.1f}% late<extra></extra>'}],
    LAYOUT('', 400, {xaxis:{title:'avg delivery days'}, yaxis:{title:'late %', ticksuffix:'%'}}));
  document.getElementById('t-geo').innerHTML = table(DATA.states_detail, [
    {key:'state',label:'State'},{key:'revenue',label:'Revenue',num:true,fmt:money},
    {key:'revenue_share_pct',label:'Share %',num:true,fmt:v=>v.toFixed(1)},
    {key:'late_rate_pct',label:'Late %',num:true,fmt:v=>v.toFixed(1)},
    {key:'avg_delivery_days',label:'Days',num:true,fmt:v=>v.toFixed(1)},
    {key:'avg_review_score',label:'Review',num:true,fmt:v=>v.toFixed(2)}]);

  // Predictive
  const risk = DATA.risk;
  document.getElementById('predict-kpis').innerHTML = '<div class="kpis">' + [
    ['Orders scored', num(risk.orders_scored||0), 'out-of-time holdout'],
    ['Flagged (top 10%)', num(risk.flagged||0), 'orders to act on'],
    ['Precision', (risk.precision_pct||0)+'%', 'flagged orders that were late'],
    ['Recall', (risk.recall_pct||0)+'%', 'of all late orders caught'],
    ['Base rate', (risk.base_rate_pct||0)+'%', 'late rate in the window'],
  ].map(([l,v,n])=>`<div class="kpi"><div class="label">${l}</div>
     <div class="value">${v}</div><div class="note">${n}</div></div>`).join('') + '</div>';
  draw('c-risk-state', [{x:(risk.flagged_by_state||[]).map(r=>r.customer_state),
    y:(risk.flagged_by_state||[]).map(r=>r.late_caught), type:'bar', marker:{color:C.red},
    hovertemplate:'%{x}<br>%{y} late orders caught<extra></extra>'}],
    LAYOUT('', 400, {yaxis:{gridcolor:'#efeae0'}}));
  if(DATA.holdout.length){
    const traces = [
      {x:DATA.holdout.map(r=>r.week_start), y:DATA.holdout.map(r=>r.actual), type:'scatter',
       mode:'lines', name:'Actual', line:{color:C.navy, width:3}},
      {x:DATA.holdout.map(r=>r.week_start), y:DATA.holdout.map(r=>r.mean_4_weeks), type:'scatter',
       mode:'lines', name:'4-week mean (shipped)', line:{color:C.emerald, width:2, dash:'dot'}},
      {x:DATA.holdout.map(r=>r.week_start), y:DATA.holdout.map(r=>r.gbm_recursive), type:'scatter',
       mode:'lines', name:'GBM (rejected)', line:{color:C.gold, width:2, dash:'dot'}}
    ];
    draw('c-forecast', traces, LAYOUT('', 400, {showlegend:true,
      yaxis:{tickprefix:'R$', tickformat:'~s'}}));
  }
  document.getElementById('t-models').innerHTML = table(
    (DATA.registry.models||[]).map(m=>({name:m.name, status:m.status, metric:m.primary_metric,
      value:typeof m.primary_value==='number'?m.primary_value.toFixed(3):m.primary_value,
      headline:m.headline})),
    [{key:'name',label:'Model'},{key:'status',label:'Status'},
     {key:'metric',label:'Metric'},{key:'value',label:'Value',num:true},
     {key:'headline',label:'Honest read'}]);

  // Registry page
  document.getElementById('t-registry').innerHTML = table(
    (DATA.registry.models||[]).map(m=>({name:m.name, task:m.task, status:m.status,
      metric:m.primary_metric,
      value:typeof m.primary_value==='number'?m.primary_value.toFixed(3):m.primary_value,
      artefacts:`${m.artefacts_present}/${m.artefacts_present+(m.artefacts_missing||[]).length}`,
      headline:m.headline})),
    [{key:'name',label:'Model'},{key:'task',label:'Task'},{key:'status',label:'Status'},
     {key:'metric',label:'Primary metric'},{key:'value',label:'Value',num:true},
     {key:'artefacts',label:'Artefacts'},{key:'headline',label:'Honest read'}]);
}

render();
</script>
</body>
</html>
"""


def main() -> None:
    data = build_data()
    payload = json.dumps(data, separators=(",", ":"), default=str)
    html = HTML.replace("__DATA__", payload)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # Explicit UTF-8: the template carries non-ASCII characters (·, –, —) and
    # the default locale encoding wrote them as Windows-1252 bytes on one
    # machine, which made the committed dashboards/index.html invalid UTF-8
    # even though it declares charset="utf-8".
    OUT.write_text(html, encoding="utf-8")
    LEGACY.parent.mkdir(parents=True, exist_ok=True)
    LEGACY.write_text(html, encoding="utf-8")
    size_mb = OUT.stat().st_size / 1e6
    print(f"wrote {OUT.relative_to(ROOT)} ({size_mb:.2f} MB)")
    print(f"wrote {LEGACY.relative_to(ROOT)}")
    print(f"cube rows: {len(data['cube']):,} · states: {len(data['states'])} · "
          f"categories: {len(data['categories'])}")


if __name__ == "__main__":
    main()
