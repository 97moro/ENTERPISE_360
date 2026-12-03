-- ENTERPRISE 360 - facts
-- grain: fact_orders = 1 row per order, fact_order_items = 1 row per order line,
--        fact_payments = 1 row per payment, fact_reviews = 1 row per review.
-- Payments and reviews are aggregated to the order grain BEFORE joining the
-- order fact, so an order with three payment rows can never triple its revenue.

DROP TABLE IF EXISTS warehouse.fact_orders CASCADE;
CREATE TABLE warehouse.fact_orders AS
WITH items AS (
    SELECT order_id,
           count(*)                                          AS item_lines,
           count(DISTINCT product_id)                        AS distinct_products,
           count(DISTINCT seller_id)                         AS distinct_sellers,
           sum(NULLIF(trim(price), '')::numeric)             AS product_revenue,
           sum(NULLIF(trim(freight_value), '')::numeric)     AS freight_revenue,
           (array_agg(seller_id ORDER BY NULLIF(trim(price), '')::numeric DESC NULLS LAST))[1] AS main_seller
    FROM staging.stg_order_items
    GROUP BY 1
),
pay AS (
    SELECT order_id,
           sum(NULLIF(trim(payment_value), '')::numeric)      AS payment_total,
           max(NULLIF(trim(payment_installments), '')::int)   AS max_installments,
           count(*)                                           AS payment_rows,
           (array_agg(payment_type ORDER BY NULLIF(trim(payment_value), '')::numeric DESC NULLS LAST))[1] AS primary_payment_type
    FROM staging.stg_order_payments
    GROUP BY 1
),
rev AS (
    SELECT order_id,
           (array_agg(NULLIF(trim(review_score), '')::int
                      ORDER BY NULLIF(trim(review_creation_date), '')::timestamp DESC NULLS LAST))[1] AS review_score,
           count(*) AS review_rows
    FROM staging.stg_order_reviews
    GROUP BY 1
)
SELECT
    o.order_id,
    c.customer_unique_id                              AS customer_key,
    o.order_purchase_timestamp::timestamp::date       AS date_key,
    o.order_status,
    o.order_purchase_timestamp::timestamp             AS purchase_ts,
    NULLIF(trim(o.order_approved_at), '')::timestamp  AS approved_ts,
    NULLIF(trim(o.order_delivered_carrier_date), '')::timestamp AS shipped_ts,
    NULLIF(trim(o.order_delivered_customer_date), '')::timestamp AS delivered_ts,
    NULLIF(trim(o.order_estimated_delivery_date), '')::timestamp AS estimated_ts,
    (NULLIF(trim(o.order_delivered_customer_date), '')::timestamp::date
        - o.order_purchase_timestamp::timestamp::date) AS delivery_days,
    (NULLIF(trim(o.order_delivered_customer_date), '')::timestamp::date
        - NULLIF(trim(o.order_estimated_delivery_date), '')::timestamp::date) AS days_vs_estimate,
    CASE WHEN NULLIF(trim(o.order_delivered_customer_date), '') IS NOT NULL
          AND NULLIF(trim(o.order_estimated_delivery_date), '') IS NOT NULL
         THEN NULLIF(trim(o.order_delivered_customer_date), '')::timestamp
              > NULLIF(trim(o.order_estimated_delivery_date), '')::timestamp
    END AS is_late,
    i.item_lines,
    i.distinct_products,
    i.distinct_sellers,
    coalesce(i.product_revenue, 0)                    AS product_revenue,
    coalesce(i.freight_revenue, 0)                    AS freight_revenue,
    coalesce(i.product_revenue, 0) + coalesce(i.freight_revenue, 0) AS gmv,
    p.payment_total,
    p.max_installments,
    p.payment_rows,
    p.primary_payment_type,
    r.review_score,
    r.review_rows,
    upper(c.customer_state)                           AS customer_state,
    lpad(c.customer_zip_code_prefix, 5, '0')          AS customer_zip_prefix,
    s.state                                           AS seller_state_main
FROM staging.stg_orders o
LEFT JOIN staging.stg_customers c ON c.customer_id = o.customer_id
LEFT JOIN items i                 ON i.order_id = o.order_id
LEFT JOIN pay p                   ON p.order_id = o.order_id
LEFT JOIN rev r                   ON r.order_id = o.order_id
LEFT JOIN warehouse.dim_seller s  ON s.seller_key = i.main_seller;

ALTER TABLE warehouse.fact_orders ADD PRIMARY KEY (order_id);

DROP TABLE IF EXISTS warehouse.fact_order_items CASCADE;
CREATE TABLE warehouse.fact_order_items AS
SELECT
    i.order_id,
    NULLIF(trim(i.order_item_id), '')::int            AS order_item_id,
    i.product_id                                      AS product_key,
    i.seller_id                                       AS seller_key,
    c.customer_unique_id                              AS customer_key,
    o.order_purchase_timestamp::timestamp::date       AS date_key,
    o.order_status,
    NULLIF(trim(i.shipping_limit_date), '')::timestamp AS shipping_limit_ts,
    NULLIF(trim(i.price), '')::numeric                AS price,
    NULLIF(trim(i.freight_value), '')::numeric        AS freight_value,
    NULLIF(trim(i.price), '')::numeric + NULLIF(trim(i.freight_value), '')::numeric AS line_total,
    p.category_en,
    p.category_pt,
    upper(c.customer_state)                           AS customer_state,
    f.delivered_ts,
    f.estimated_ts,
    f.delivery_days,
    f.is_late,
    f.review_score
FROM staging.stg_order_items i
JOIN staging.stg_orders o        ON o.order_id = i.order_id
LEFT JOIN staging.stg_customers c ON c.customer_id = o.customer_id
LEFT JOIN warehouse.dim_product p ON p.product_key = i.product_id
LEFT JOIN warehouse.fact_orders f ON f.order_id = i.order_id;

ALTER TABLE warehouse.fact_order_items
      ADD PRIMARY KEY (order_id, order_item_id);

DROP TABLE IF EXISTS warehouse.fact_payments CASCADE;
CREATE TABLE warehouse.fact_payments AS
SELECT order_id,
       NULLIF(trim(payment_sequential), '')::int   AS payment_sequential,
       payment_type,
       NULLIF(trim(payment_installments), '')::int AS installments,
       NULLIF(trim(payment_value), '')::numeric    AS payment_value
FROM staging.stg_order_payments;

DROP TABLE IF EXISTS warehouse.fact_reviews CASCADE;
CREATE TABLE warehouse.fact_reviews AS
SELECT review_id,
       order_id,
       NULLIF(trim(review_score), '')::int AS review_score,
       NULLIF(trim(review_creation_date), '')::timestamp AS creation_ts,
       NULLIF(trim(review_answer_timestamp), '')::timestamp AS answered_ts,
       (NULLIF(trim(review_comment_message), '') IS NOT NULL) AS has_comment,
       length(NULLIF(trim(review_comment_message), '')) AS comment_length
FROM staging.stg_order_reviews;
