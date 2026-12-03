-- ENTERPRISE 360 - database schemas
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS warehouse;
CREATE SCHEMA IF NOT EXISTS marts;

COMMENT ON SCHEMA staging   IS 'Raw copies of the source CSVs, all columns TEXT so a bad row fails loudly at cast time, not at load time.';
COMMENT ON SCHEMA warehouse IS 'Star schema: dimensions and facts, typed and constrained.';
COMMENT ON SCHEMA marts     IS 'Business-ready aggregates consumed by dashboards, Power BI exports and the application.';
