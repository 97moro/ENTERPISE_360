# TASK TRACKER

Last updated: 2026-12-01 (V2)

## V2 workstreams - completed and verified

| # | Workstream | Evidence |
|---|---|---|
| 1 | Codebase audit | `docs/archive/AUDIT_REPORT.md` - 16 findings, all closed or documented |
| 2 | Analytical validation | `reports/validation/` - 22 reconciliation checks (0 failures), 12 leakage checks (0 failures), 13/13 notebooks executed, 34/34 queries |
| 3 | Advanced dashboard | `dashboards/index.html` - 9 sections, filter bar over an 11,657-row cube, per-panel CSV export, screenshots in `docs/img/` |
| 4 | Streamlit application | `application/frontend/app.py` - 10 sections, global filters, deep links, exports; screenshots in `docs/img/` |
| 5 | Power BI | `docs/v2/POWERBI_IMPLEMENTATION_GUIDE.md`, `powerbi/dax/measures.dax`, `powerbi/theme/`, 22 exported datasets, 8 validated relationships |
| 6 | Model improvements | 6 models re-evaluated with CV + baselines; delivery risk kept, challenger rejected with evidence; sales/demand verdicts corrected |
| 7 | Testing | 38 tests, 0 failures (`tests/test_v2.py` plus the V1 suite) |
| 8 | Deployment | `deploy/` (Dockerfile, compose, entrypoint, env), `docs/v2/OPERATIONS.md` |
| 9 | Client presentation | `presentation/ENTERPRISE_360_V2_DECK.pptx` (8 slides, generated from artefacts) |

## Verified in this environment

- PostgreSQL warehouse rebuilt from the nine raw CSVs in 9.8 s; 25 marts; 34 queries; 0 failures
- Models trained end to end; every metric in the docs is read from `models/*/metrics.json`
- Streamlit app served on :8501 and screenshotted; FastAPI exercised through `TestClient`
- Dashboard rendered headless and screenshotted; all nine sections present

## Not verified (do not mark complete)

- A Power BI `.pbix` was never built or opened; datasets, relationships, measures and specs only
- No Docker image was built (no daemon here); the Dockerfile and compose file are written and reviewed
- Streamlit Community Cloud deployment needs the owner's account
- `/delivery/score/{order_id}` serves stored out-of-time scores, not live scoring
- Financial figures (cost, marketing, returns) remain synthetic and labelled
