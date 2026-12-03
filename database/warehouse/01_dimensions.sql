-- ENTERPRISE 360 - dimensions
DROP TABLE IF EXISTS warehouse.dim_date CASCADE;
CREATE TABLE warehouse.dim_date (
    date_key    DATE PRIMARY KEY,
    year        INT  NOT NULL,
    quarter     INT  NOT NULL,
    month       INT  NOT NULL,
    day         INT  NOT NULL,
    iso_dow     INT  NOT NULL,
    day_name    TEXT NOT NULL,
    year_month  TEXT NOT NULL,
    month_label TEXT NOT NULL,
    is_weekend  BOOLEAN NOT NULL
);

INSERT INTO warehouse.dim_date
SELECT d::date,
       EXTRACT(YEAR FROM d)::int,
       EXTRACT(QUARTER FROM d)::int,
       EXTRACT(MONTH FROM d)::int,
       EXTRACT(DAY FROM d)::int,
       EXTRACT(ISODOW FROM d)::int,
       trim(to_char(d, 'Dy')),
       to_char(d, 'YYYY-MM'),
       to_char(d, 'Mon YYYY'),
       EXTRACT(ISODOW FROM d) IN (6, 7)
FROM generate_series(DATE '2016-01-01', DATE '2018-12-31', INTERVAL '1 day') AS d;

-- One row per person. customer_id is an order account (one per order),
-- customer_unique_id is the human being - counting the wrong one makes repeat
-- customers look like new customers.
DROP TABLE IF EXISTS warehouse.dim_customer CASCADE;
CREATE TABLE warehouse.dim_customer AS
SELECT customer_unique_id AS customer_key,
       count(DISTINCT customer_id) AS order_accounts,
       max(customer_city)  AS city,
       max(upper(customer_state)) AS state,
       min(lpad(customer_zip_code_prefix, 5, '0')) AS zip_prefix
FROM staging.stg_customers
GROUP BY 1;

ALTER TABLE warehouse.dim_customer ADD PRIMARY KEY (customer_key);

DROP TABLE IF EXISTS warehouse.dim_product CASCADE;
CREATE TABLE warehouse.dim_product AS
SELECT p.product_id AS product_key,
       coalesce(nullif(trim(p.product_category_name), ''), 'unknown') AS category_pt,
       coalesce(t.product_category_name_english, 'unknown') AS category_en,
       NULLIF(trim(p.product_weight_g), '')::numeric AS weight_g,
       NULLIF(trim(p.product_length_cm), '')::numeric AS length_cm,
       NULLIF(trim(p.product_height_cm), '')::numeric AS height_cm,
       NULLIF(trim(p.product_width_cm), '')::numeric AS width_cm,
       NULLIF(trim(p.product_photos_qty), '')::int AS photos_qty,
       NULLIF(trim(p.product_name_lenght), '')::int AS name_length,
       NULLIF(trim(p.product_description_lenght), '')::int AS description_length
FROM staging.stg_products p
LEFT JOIN staging.stg_category_translation t
       ON t.product_category_name = p.product_category_name;

ALTER TABLE warehouse.dim_product ADD PRIMARY KEY (product_key);
ALTER TABLE warehouse.dim_product
      ADD COLUMN volume_cm3 numeric
      GENERATED ALWAYS AS (length_cm * height_cm * width_cm) STORED;

DROP TABLE IF EXISTS warehouse.dim_seller CASCADE;
CREATE TABLE warehouse.dim_seller AS
SELECT seller_id AS seller_key,
       lpad(seller_zip_code_prefix, 5, '0') AS zip_prefix,
       seller_city AS city,
       upper(seller_state) AS state
FROM staging.stg_sellers;

ALTER TABLE warehouse.dim_seller ADD PRIMARY KEY (seller_key);

-- The raw geolocation file has many points per zip prefix. Keeping one
-- representative point (median) prevents the classic join that multiplies rows.
DROP TABLE IF EXISTS warehouse.dim_geo CASCADE;
CREATE TABLE warehouse.dim_geo AS
SELECT lpad(geolocation_zip_code_prefix, 5, '0') AS zip_prefix,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY geolocation_lat::numeric) AS lat,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY geolocation_lng::numeric) AS lng,
       upper(max(geolocation_state)) AS state,
       count(*) AS points
FROM staging.stg_geolocation
WHERE geolocation_zip_code_prefix IS NOT NULL
GROUP BY 1;

ALTER TABLE warehouse.dim_geo ADD PRIMARY KEY (zip_prefix);
