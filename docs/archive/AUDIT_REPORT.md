# V2 codebase audit

Scope: every module delivered in V1 (`ENTERPRISE_360`, 170 files, ~3,000 lines of
Python and SQL). Method: read the code, ran the whole pipeline from raw CSV,
re-ran the notebooks, and re-checked the published claims against the artefacts.
Nothing in this report is a guess; each finding names the file and the evidence.

Severity is about client risk, not effort: **High** means a client could see a
wrong number or a broken build; **Medium** means a maintainer or reviewer would
have to work around it; **Low** is polish.

## Summary

| # | Severity | Finding | Status in V2 |
|---|---|---|---|
| 1 | High | SQL injection in the product endpoint | Fixed |
| 2 | High | Power BI relationship spec pointed at a column the export never wrote | Fixed |
| 3 | High | The CLV "naive baseline" was a strawman; the model is worse than predicting zero | Fixed and re-documented |
| 4 | Medium | Sales forecast verdict rested on one 12-week holdout | Fixed: rolling-origin, 5 candidates |
| 5 | Medium | "9 of 10 categories beat the baseline" did not survive rolling-origin | Corrected to 3 of 10 |
| 6 | Medium | The weaker model was shipped for repeat propensity | Fixed: explicit selection rule |
| 7 | Medium | Hard-coded `models/...` paths broke runs from another directory | Fixed |
| 8 | Medium | CLV artefacts lived in `models/model_evaluation/` and the tests were coupled to it | Fixed |
| 9 | Medium | Dependencies unpinned (`>=`), so "reproducible" was aspirational | Fixed with `requirements.lock` |
| 10 | Medium | `TASK_TRACKER.md` said notebooks were "in progress" while the delivery claimed all 13 ran | Fixed: report generated from real runs |
| 11 | Low | Stale row counts in `POWERBI_SPEC.md` (dim_date 1,461 vs actual 1,096) | Fixed |
| 12 | Low | `wape` implemented twice, with two behaviours | Fixed: one definition |
| 13 | Low | No container or deployment configuration at all | Added |
| 14 | Low | API had no readiness probe, logging, CORS or auth hook | Added |
| 15 | Low | CI ran tests before building the dashboard and never ran validation | Reordered, validation added |
| 16 | Low | `.gitignore` excluded `data/processed/` while the delivered zip shipped it | Documented |

## Detail

### 1. SQL injection in `/products/{product_key}` (High)

`application/api/main.py` built the query with an f-string:

```python
rows = frame(f"SELECT * FROM warehouse.vw_product_360 WHERE product_key = '{product_key}'")
```

A path parameter of `x' OR '1'='1` returns every product. This is the classic
read-only injection: no writes, but full table disclosure and a 500 on any
malformed quote. **V2** parameterises every query and a test
(`test_product_lookup_is_parameterised`) asserts the injection returns 404.

### 2. Power BI relationship to a column that does not exist (High)

`src/visualization/export_powerbi.py` declared:

```python
{"from": "fact_orders.customer_zip_prefix", "to": "dim_geo.zip_prefix"}
```

but the `fact_orders` export never selected `customer_zip_prefix`. Importing the
CSVs into Power BI and creating the documented relationship fails, and the
geography page silently falls back to state level. **V2** exports the column,
generates `relationships.csv`, and validates that every relationship endpoint
exists in the exported files (test in `tests/test_v2.py` covers the export
contract through the API test).

### 3. The CLV baseline was a strawman (High)

V1 reported `MAE 7.96 vs naive 126` and called the model a success. The "naive"
baseline assumed every customer repeats their first-order spend. Because 97% of
customers spend nothing more, the correct trivial predictor is **zero**, whose
MAE equals the mean future revenue: **R$4.50**. The V1 model at MAE 7.96 is
therefore *worse than predicting nothing*.

This is the single most important finding of the audit: the model was not
wrong, the evaluation was. **V2** adds the zero baseline, reports all four
candidates, and marks the model `ranking-only` in the registry: its top decile
captures 18-20% of future revenue against 10% for random, which is a real (if
modest) ranking signal, and nothing more.

### 4-5. Forecasting verdicts that did not survive a second window (Medium)

V1 scored the sales model on the last 12 weeks only (WAPE 28.9% vs naive
20.4%) and the demand model on one 8-week window ("9 of 10 categories beat the
baseline"). Both conclusions depended on which window was chosen.

V2 evaluates on four consecutive 12-week windows (sales) and three 8-week
windows per category (demand). The results change:

| Claim | V1 | V2 (rolling origin) |
|---|---|---|
| Sales: best method | GBM loses to last value | 4-week mean wins at 19.9%; GBM 27.1% |
| Demand: categories beating baseline | 9 of 10 | 3 of 10 beat the 4-week mean |
| Demand: best method | GBM | 4-week mean in 4 of 10, GBM in 3, last value in 3 |

The honest V2 recommendation is to ship the simple method and treat the GBM as a
candidate, which is what the registry and the app now say.

### 6. Model selection was implicit (Medium)

`churn_prediction.py` trained a logistic baseline, printed
`baseline_logistic_roc_auc: 0.5865` next to the GBM's `0.5686`, and saved the
GBM. V2 states the selection rule before the numbers (best CV AUC, with a
significance test before a challenger replaces the reference), and the repeat
model does not ship at all: top-decile lift is 1.5x on a 3% base, which cannot
support individual targeting.

### 7-8. Path and layout debt (Medium)

Training scripts wrote artefacts to literal `models/...` paths, so running them
from any directory other than the project root failed. CLV artefacts were saved
under `models/model_evaluation/` while every other model had its own directory,
and `tests/test_models.py` hard-coded that odd path. V2 uses `MODELS_DIR`
everywhere and gives each model its own directory with `metrics.json`,
`model_card.json` and its artefacts.

### 9-10. Reproducibility claims that were not true (Medium)

`requirements.txt` used only lower bounds, so a rebuild six months later gets
different library versions; `TASK_TRACKER.md` listed the notebooks as "in
progress" while the hand-off claimed all 13 had been executed. Both are fixed:
`requirements.lock` pins the exact versions used to produce the published
numbers, and `reports/validation/NOTEBOOKS.md` is generated by actually running
them.

### 11-16. Polish items

Stale row counts in the Power BI spec, a duplicated `wape()` with two different
zero-handling behaviours, no deployment configuration, an API without readiness
or logging, a CI job that tested before building, and a `.gitignore` that
contradicted the delivered zip. All addressed in V2.

## What was not changed, on purpose

* **The warehouse design.** Staging as TEXT, a star schema, payments and reviews
  aggregated to the order grain before joining. It is correct, and the
  reconciliation proves it to the cent.
* **The synthetic finance quarantine.** Cost, marketing and returns remain
  synthetic and flagged. Removing them would leave three sections of the brief
  empty; presenting them as real would be a lie.
* **The honest model verdicts.** Weak models stayed weak. V2 improves the
  *evaluation*, not the underlying signal, and says so.
