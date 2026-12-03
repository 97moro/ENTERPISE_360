# PROJECT MASTER PLAN - ENTERPRISE 360

## Objective

Deliver one integrated enterprise analytics platform (not a folder of notebooks) on real
public e-commerce data, with an honest separation between real and simulated content.

## Phases

| Phase | Scope | Status |
|---|---|---|
| 0 | Project architecture, folder tree, master plan, tracker, data sources | done |
| 1 | Business environment: fictional company, 34 business questions, KPI set | done |
| 2 | Data acquisition: 9 real CSVs + 3 labelled synthetic extensions, lineage | done |
| 3 | Data engineering: PostgreSQL staging -> star schema -> marts -> views | done |
| 4 | SQL library: 34 queries across six domains, exported to CSV | done |
| 5 | Analytics: executive, sales, customer, product, finance, supply chain | done |
| 6 | Machine learning: 6 models with time-based validation and model cards | done |
| 7 | BI: star-schema exports + dashboard specs + static 7-page dashboard | done |
| 8 | Application: Streamlit app (9 sections) + FastAPI service | done |
| 9 | Notebooks: 13 stage-by-stage notebooks | in progress |
| 10 | Quality: tests, CI, reproducible build | done |
| 11 | Reporting: executive report, technical documentation, README | done |

## Deliberate scope decisions

- **PostgreSQL over DuckDB** because the brief asks for a PostgreSQL analytical database;
  the bundled server keeps it reproducible without an install.
- **Synthetic finance, quarantined** instead of leaving financial sections empty or
  inventing numbers inside the real facts.
- **Naive baselines everywhere**, so a model is only called good when it beats one.
- **No row inflation**: synthetic tables add documented rows (2,970 returns, 100 spend
  rows), not padding to look large.
