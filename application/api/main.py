"""ENTERPRISE 360 - FastAPI service (V2).

Exposes the marts so a frontend, a partner or another service can consume them
without touching PostgreSQL.

V2 changes
----------
* every query is parameterised - V1 built one endpoint by string interpolation,
  which is a SQL-injection hole (see docs/v2/SECURITY_REVIEW.md);
* `/health` (liveness) and `/ready` (readiness, checks the database) are separate;
* structured request logging with latency, and a JSON error body;
* a whitelist for the CSV export endpoint: a caller can only export a named
  dataset, never an arbitrary query;
* optional API key (`E360_API_KEY`): when set, every data route requires it.

    uvicorn application.api.main:app --port 8000
    curl localhost:8000/kpis
"""
from __future__ import annotations

import io
import logging
import os
import sys
import time
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.utils import db  # noqa: E402
from src.utils.logging import configure_logging  # noqa: E402

configure_logging()
log = logging.getLogger("enterprise360.api")

APP_VERSION = "2.0.0"
API_KEY = os.environ.get("E360_API_KEY", "")

app = FastAPI(title="ENTERPRISE 360 API", version=APP_VERSION,
              description="Aurora Commerce Group analytics API (Olist data). "
                          "Cost, marketing and returns figures are synthetic.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("E360_CORS_ORIGINS", "*").split(","),
    allow_methods=["GET"],
    allow_headers=["*"],
)

# Datasets a caller may export. Names only - never raw SQL.
EXPORTS = {
    "orders": "SELECT * FROM warehouse.vw_order_360",
    "monthly_revenue": "SELECT * FROM marts.mart_monthly_revenue ORDER BY month_start",
    "category_performance": "SELECT * FROM marts.mart_category_performance ORDER BY revenue DESC",
    "state_performance": "SELECT * FROM marts.mart_state_performance ORDER BY revenue DESC",
    "customer_rfm": "SELECT * FROM marts.mart_customer_rfm",
    "delivery_performance": "SELECT * FROM marts.mart_delivery_performance ORDER BY year_month",
    "financial_monthly": "SELECT * FROM marts.mart_financial_monthly ORDER BY month",
}


@app.middleware("http")
async def log_requests(request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = (time.perf_counter() - started) * 1000
    log.info("request", extra={"path": request.url.path, "method": request.method,
                               "status": response.status_code, "ms": round(elapsed, 1)})
    response.headers["X-Response-Time-ms"] = f"{elapsed:.1f}"
    return response


def require_key(x_api_key: str | None = Header(default=None)) -> None:
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="invalid or missing API key")


def frame(sql: str, params: tuple | None = None):
    """Run a query and return JSON-safe records (NaN -> null)."""
    import pandas as pd

    if params:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
        df = pd.DataFrame(rows, columns=cols)
    else:
        df = db.to_df(sql)
    df = df.replace({float("nan"): None})
    return df.to_dict(orient="records")


@app.get("/health")
def health():
    """Liveness: the process answers. Does not touch the database."""
    return {"status": "ok", "version": APP_VERSION}


@app.get("/ready")
def ready():
    """Readiness: the database answers and the marts exist."""
    try:
        marts = db.query("SELECT count(*) FROM information_schema.tables "
                         "WHERE table_schema = 'marts'")[1][0][0]
        kpis = db.query("SELECT count(*) FROM marts.mart_executive_kpis")[1][0][0]
    except Exception as exc:  # noqa: BLE001
        log.error("readiness failed: %s", exc)
        return JSONResponse(status_code=503,
                            content={"status": "not ready", "detail": str(exc)[:200]})
    return {"status": "ready", "marts": marts, "kpi_rows": kpis}


@app.get("/kpis", dependencies=[Depends(require_key)])
def kpis():
    return frame("SELECT * FROM marts.mart_executive_kpis")


@app.get("/sales/monthly", dependencies=[Depends(require_key)])
def monthly():
    return frame("SELECT * FROM marts.mart_monthly_revenue ORDER BY month_start")


@app.get("/sales/categories", dependencies=[Depends(require_key)])
def categories(limit: int = Query(15, ge=1, le=100)):
    return frame("SELECT * FROM marts.mart_category_performance ORDER BY revenue DESC "
                 "LIMIT %s", (limit,))


@app.get("/sales/weekday-hour", dependencies=[Depends(require_key)])
def weekday_hour():
    return frame("""
        SELECT d.day_name, extract(isodow FROM o.purchase_ts)::int AS dow,
               extract(hour FROM o.purchase_ts)::int AS hour, count(*) AS orders
        FROM warehouse.fact_orders o
        JOIN warehouse.dim_date d ON d.date_key = o.date_key
        WHERE o.purchase_ts >= TIMESTAMP '2017-01-01' AND o.purchase_ts < TIMESTAMP '2018-09-01'
        GROUP BY 1, 2, 3 ORDER BY 2, 3
    """)


@app.get("/customers/segments", dependencies=[Depends(require_key)])
def segments():
    return frame("""SELECT segment, count(*) AS customers, sum(monetary) AS revenue
                    FROM marts.mart_customer_rfm GROUP BY 1 ORDER BY revenue DESC""")


@app.get("/customers/cohorts", dependencies=[Depends(require_key)])
def cohorts():
    return frame("SELECT * FROM marts.mart_cohort_retention ORDER BY cohort, month_offset")


@app.get("/delivery/states", dependencies=[Depends(require_key)])
def states():
    return frame("SELECT * FROM marts.mart_state_performance ORDER BY revenue DESC")


@app.get("/delivery/sellers", dependencies=[Depends(require_key)])
def sellers(limit: int = Query(20, ge=1, le=100)):
    return frame("SELECT * FROM marts.mart_seller_performance ORDER BY revenue_rank LIMIT %s",
                 (limit,))


@app.get("/delivery/score/{order_id}", dependencies=[Depends(require_key)])
def delivery_score(order_id: str):
    """Out-of-time risk score for an order, if it was in the evaluation window."""
    import pandas as pd

    path = ROOT / "models" / "delivery_risk" / "test_scores.csv"
    if not path.exists():
        raise HTTPException(status_code=503, detail="model scores not built")
    scores = pd.read_csv(path)
    row = scores[scores["order_id"] == order_id]
    if row.empty:
        raise HTTPException(status_code=404,
                            detail="order not in the scored evaluation window")
    record = row.iloc[0].to_dict()
    record["flagged"] = bool(record.get("flagged"))
    record["note"] = "score from the out-of-time holdout; not a live scoring service"
    return record


@app.get("/finance/monthly", dependencies=[Depends(require_key)])
def finance():
    return frame("SELECT * FROM marts.mart_financial_monthly ORDER BY month")


@app.get("/products/{product_key}", dependencies=[Depends(require_key)])
def product(product_key: str):
    rows = frame("SELECT * FROM warehouse.vw_product_360 WHERE product_key = %s", (product_key,))
    if not rows:
        raise HTTPException(status_code=404, detail="product not found")
    return rows[0]


@app.get("/models", dependencies=[Depends(require_key)])
def models():
    """Model registry: what exists, how it scored, and whether it is in production."""
    path = ROOT / "models" / "registry.json"
    if not path.exists():
        raise HTTPException(status_code=503, detail="registry not built")
    import json

    return json.loads(path.read_text())


@app.get("/forecast/sales", dependencies=[Depends(require_key)])
def forecast_sales():
    import json
    import pandas as pd

    metrics_path = ROOT / "models" / "sales_forecasting" / "metrics.json"
    holdout_path = ROOT / "models" / "sales_forecasting" / "holdout_predictions.csv"
    if not metrics_path.exists():
        raise HTTPException(status_code=503, detail="forecast not built")
    payload = {"metrics": json.loads(metrics_path.read_text())}
    if holdout_path.exists():
        payload["holdout"] = pd.read_csv(holdout_path).to_dict(orient="records")
    return payload


@app.get("/export/{dataset}", dependencies=[Depends(require_key)])
def export(dataset: str):
    """Stream a whitelisted dataset as CSV."""
    if dataset not in EXPORTS:
        raise HTTPException(status_code=404,
                            detail=f"unknown dataset; choose one of {sorted(EXPORTS)}")
    df = db.to_df(EXPORTS[dataset])
    buffer = io.StringIO()
    df.to_csv(buffer, index=False)
    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{dataset}.csv"'},
    )
