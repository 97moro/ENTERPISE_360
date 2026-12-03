# Technical Documentation

Everything an engineer needs to run, extend and review this project.

## 1. What this is

An end-to-end analytics platform over the public Olist Brazilian e-commerce dataset: PostgreSQL warehouse (staging → warehouse → marts), a 34-query SQL library, 13 executed notebooks, six models, a Power BI-ready export, a static dashboard, a Streamlit app and a FastAPI service.

The business frame (Aurora Commerce Group) is fictional. Transactions are real Olist data. Costs, marketing spend and returns are synthetic and flagged.

## 2. Repository layout

```
database/          schemas, staging DDL, warehouse dims/facts, marts, views
src/
  ingestion/       download_data.py, generate_synthetic.py
  transformation/  load_postgres.py, build_marts.py
  analytics/       run_sql_library.py
  machine_learning/ train_delivery_risk, churn_prediction,
                    customer_segmentation, clv_estimation
  forecasting/     sales_forecasting.py, demand_forecasting.py
  visualization/   export_powerbi.py, make_charts.py
  utils/           config.py, db.py
sql/               the 34-query library (sales, customers, products,
                   finance, logistics, executive)
notebooks/         13 executed notebooks
dashboards/        executive/index.html (self-contained, 7 pages)
application/       frontend/app.py (Streamlit), api/main.py (FastAPI)
models/            trained artifacts + metrics.json per model
data/              raw (gitignored), synthetic, processed
reports/           executive_report/, technical_documentation/, figures/
docs/              requirements, sources, architecture, findings, model cards
tests/             pytest suite
```

## 3. Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

make data        # download the 9 Olist CSVs (~120 MB) + generate the synthetic layer
make db          # create schemas, load staging, build dims/facts/indexes
make marts       # build the 21 marts + views
make queries     # run the 34-query library, export to data/processed/query_results
make models      # train all six models, write metrics.json
make dashboard   # rebuild dashboards/executive/index.html
make charts      # render reports/figures
make powerbi     # export model-ready CSVs to data/processed/powerbi
make test        # unittest suite
make all         # data -> db -> marts -> queries -> models -> dashboard -> powerbi
```

PostgreSQL is bundled through the `pgserver` package, so nothing needs installing or configuring. The first run creates `data/processed/pgdata`. To use an existing server instead:

```bash
export E360_DSN="postgresql://user:pass@host:5432/enterprise_360"
```

## 4. Data model

**staging** — one table per source CSV, all columns loaded as text (`stg_orders`, `stg_order_items`, `stg_order_payments`, `stg_order_reviews`, `stg_customers`, `stg_products`, `stg_sellers`, `stg_geolocation`, `stg_category_translation`), plus three synthetic tables (`syn_product_cost`, `syn_marketing_spend`, `syn_returns`).

**warehouse** — `dim_customer`, `dim_product`, `dim_seller`, `dim_date`, `dim_geography`, `fact_sales`, `fact_order`, `fact_payment`, `fact_review`, `fact_delivery`, plus the synthetic fact tables. Indexed on the natural join keys and date columns.

**marts** — 21 analysis-ready tables, one per business question family: `mart_executive_kpis`, `mart_monthly_revenue`, `mart_state_performance`, `mart_category_performance`, `mart_product_performance`, `mart_seller_performance`, `mart_customer_features`, `mart_customer_rfm`, `mart_cohort_retention`, `mart_delivery_performance`, `mart_delivery_vs_reviews`, `mart_delivery_features`, `mart_churn_features`, `mart_payment_mix`, `mart_order_status`, `mart_sales_series`, `mart_demand_series`, `mart_financial_monthly`, `mart_product_profitability`, `mart_returns_summary`, `mart_returns_by_reason`.

Column-level documentation: `data/data_dictionary/README.md`.

**Views** — thin convenience views over the marts for the API and the app (`database/views/01_views.sql`).

## 5. Synthetic data, precisely

Only three things are invented, all in `src/ingestion/generate_synthetic.py`, all seeded (360360) and all reproducible:

| Table | What it invents | Why it is needed |
|---|---|---|
| `syn_product_cost` | unit cost per product, from a category-level gross margin of 18-42% | Olist has no COGS |
| `syn_marketing_spend` | monthly spend by channel with a seasonal shape | Olist has no traffic or spend |
| `syn_returns` | return rate by category with a late-delivery lift | Olist has no returns |

Every mart that touches them carries `includes_synthetic_figures = true`. Nothing else is synthesised: no row inflation, no fabricated customers, no invented orders.

## 6. Models

| Model | Script | Features | Metric |
|---|---|---|---|
| Delivery risk | `train_delivery_risk.py` | order, seller, geography, timing, freight, payment | AUC 0.738 |
| Churn (180-day) | `churn_prediction.py` | first-order only (no leakage) | AUC 0.569 |
| Segmentation | `customer_segmentation.py` | RFM | silhouette 0.71 at k=2 |
| CLV (180-day) | `clv_estimation.py` | RFM + state + category | MAE 7.96, R² 0.0016 |
| Revenue forecast | `sales_forecasting.py` | monthly series | WAPE 28.9 vs 20.4 naive |
| Demand forecast | `demand_forecasting.py` | weekly category series | median WAPE 39.6 vs 43.9 naive |

Each model directory holds `metrics.json` with the full evaluation block. Model cards: `docs/MODEL_CARDS.md`.

The churn model deliberately uses first-order features only. An earlier version included second-order signals and scored well; that was leakage, since the target *is* the second order. The rewrite dropped the score from ~0.7 to 0.569 and that is the number reported.

## 7. Services

**Static dashboard** — `dashboards/executive/index.html`, self-contained (no CDN, no server), seven pages: Executive, Sales, Customers, Products, Logistics, Finance, Models. Open it in any browser.

**Streamlit app** — `application/frontend/app.py`:

```bash
python3 -m streamlit run application/frontend/app.py --server.port 8501
```

**FastAPI** — `application/api/main.py`:

```bash
python3 -m uvicorn application.api.main:app --port 8000
# GET /health /kpis /sales/monthly /sales/categories
#     /customers/segments /customers/cohorts /delivery/states
#     /finance/monthly /products/{product_key} /sellers
```

All endpoints read the marts directly; `/health` returns `marts_ready`.

## 8. Power BI

`make powerbi` writes `data/processed/powerbi/`:

- 13 model-ready CSVs (`dim_*`, `fact_*`) with clean types and stable keys
- `relationships.json` — the star-schema relationships to recreate
- `docs/POWERBI_SPEC.md` — the seven dashboard pages, visuals and measures, written as build instructions

A `.pbix` cannot be produced or validated in this environment, so none is included. The CSVs plus the spec are the deliverable; assembling the report is roughly an hour of clicking.

## 9. Tests

```bash
make test
```

14 tests in `tests/` (run with `python -m unittest discover -s tests -v`):

- `test_database.py` — row counts, referential integrity, mart existence, KPI reconciliation (mart totals vs raw aggregates)
- `test_models.py` — every `metrics.json` parses, contains the required keys, and reports scores within plausible bounds

## 10. Known limitations

1. Two years of data, thin 2016; year-over-year only for 2017 vs 2018.
2. No traffic, inventory, competitor or true cost data.
3. Repeat purchase is 3.11%, so churn/CLV/retention are near-degenerate.
4. Revenue forecasting loses to a naive baseline at monthly granularity.
5. Power BI `.pbix` not built (see §8).
6. Streamlit Cloud deployment needs the owner's own account.

## 11. Reproducing the headline numbers

```bash
make all
python3 -c "from src.utils.db import to_df; print(to_df('SELECT * FROM marts.mart_executive_kpis').T)"
```

Expected: revenue 13,541,712.78 · GMV 15,786,203.57 · orders 99,092 · customers 95,774 · AOV 136.66 · repeat rate 3.11% · late rate 8.13% · delivery 12.48 days · review 4.09.
