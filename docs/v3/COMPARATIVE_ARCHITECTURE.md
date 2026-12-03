# COMPARATIVE ARCHITECTURE - Project A vs Project B

**Project A:** the second ENTERPRISE 360 build provided for integration on 2 Dec 2026 (`ENTERPRISE_360.zip`,
65.5 MB, 242 files, fictional company "Atlas Retail Group", files dated 1 Dec 21:47-23:24).
**Project B:** the V2 build delivered by this workspace (`ENTERPRISE_360_V2.zip`, 6.7 MB,
218 files, "Aurora Commerce Group").
**Method:** both codebases were unpacked and read in full; Project B's pipeline was
re-executed end to end in this environment (raw Olist CSVs re-downloaded, warehouse built,
marts and queries rebuilt, tests run). Project A's pipeline was not executed: it needs its
own Python stack and its SQLite warehouse file is not in the zip.

## Side by side

| Dimension | Project A (Atlas) | Project B (V2 / Aurora) |
|---|---|---|
| Deliverable size | 242 files, 65.5 MB (180 MB unpacked, mostly synthetic CSVs) | 218 files, 6.7 MB |
| Warehouse | SQLite (`enterprise360.db`, 21 tables). Postgres DDL shipped but never executed | PostgreSQL 22 tables, built here in ~13 s with the bundled server |
| Data window | full dataset 2016-09-04 to 2018-10-17 | analysis window 2017-01-01 to 2018-08-31 (2016 and the truncated 2018 tail excluded, documented) |
| Raw CSVs in the zip | no, manifest only | no, download script |
| SQL library | 15 queries, 6 domains | 34 queries, 6 domains, executed and exported |
| Notebooks | 13, 46 code cells, 32 outputs (analysis lives in 8 .py scripts) | 13 notebooks + scripts, re-run by the validation layer |
| Models | 6, one holdout each | 6, expanding-window CV, rolling-origin forecasts, baselines, leakage checks, model cards, registry |
| Synthetic extensions | 6 tables, seed 42: product cost, marketing, returns, inventory, carrier SLA, warehouse hubs, plus a 483k-row finance ledger | 3 tables, seed 360360: product cost, marketing, returns |
| BI layer | 7 dashboard specs + 6 Power BI-ready marts. No PBIX, no PBIP. Its own guide says there is no Power BI Desktop in that environment | 8 page specs, 40+ DAX measures, theme file, static HTML dashboard (9 sections) |
| App / API | Streamlit 8 pages, FastAPI 6 routes | Streamlit 10 pages, FastAPI 6 routes, Dockerfile + compose, logging, health and readiness |
| Tests | 103 claimed (not re-run here; its CI smoke test skips the rebuild) | 38, re-run here: 38 pass in 3.4 s |
| Validation | 22 reconciliation checks, 12 leakage checks, documented final verification | 22 reconciliation checks, 12 leakage checks, audit report, operations report |
| Documentation | strong: business requirements (35 questions, 28 KPIs), methodology, final verification, known limitations | strong: audit, validation, model cards, Power BI implementation guide, client deck |

## Measured differences that matter

| Metric | Project A | Project B (V2) | Why they differ |
|---|---|---|---|
| Headline "GMV" | 13,372,225.55 | 15,786,203.57 | A: `SUM(price)` on delivered+shipped orders. B: `SUM(price + freight)` on the analysis window |
| Product revenue | 13,591,643.70 (all orders) | 13,541,712.78 (2017-01 to 2018-08) | different windows on the same real data |
| Delivered order value | 13,221,498.11 | 13,220,895.11 | 2 delivered orders carry no delivery timestamp in B's warehouse |
| Gross margin | 40.57% (ledger model) | 31.64% (cost model) | two different synthetic cost bases, not reconcilable by construction |
| Operating/contribution margin | 3.14% (after shipping, fee, tax, refunds) | 20.81% (after COGS, marketing, refunds) | A's ledger charges costs B's model never modelled |

The bridge is computed, not asserted: `marts.mart_metric_bridge` and
`docs/v3/METRIC_DICTIONARY.md`.

## Verdict

Project B's architecture is the foundation, as the V3 brief instructs: a real
PostgreSQL warehouse, a re-runnable pipeline, a validation layer and model
evaluation that survives scrutiny. Project A's contribution is data and
financial depth (inventory, carrier terms, hub economics, an order-level
ledger) plus a data-quality discipline (103 tests, explicit final verification)
that Project B matched rather than absorbed.

What Project A has that B cannot replace: four synthetic tables that join
perfectly to the real data (verified: 374,782 / 374,782 inventory rows and
483,015 / 483,015 ledger rows match a real key).
