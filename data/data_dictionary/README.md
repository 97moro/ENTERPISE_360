# Data dictionary

## Source files (real, `data/raw/`)

| File | Grain | Rows |
|---|---|---|
| `olist_orders_dataset.csv` | one order | 99,441 |
| `olist_order_items_dataset.csv` | one order line | 112,650 |
| `olist_order_payments_dataset.csv` | one payment | 103,886 |
| `olist_order_reviews_dataset.csv` | one review | 99,224 |
| `olist_customers_dataset.csv` | one order account | 99,441 |
| `olist_products_dataset.csv` | one product | 32,951 |
| `olist_sellers_dataset.csv` | one seller | 3,095 |
| `olist_geolocation_dataset.csv` | one zip-prefix point | 1,000,163 |
| `product_category_name_translation.csv` | category translation | 71 |

## Warehouse tables

| Table | Grain | Key columns |
|---|---|---|
| `warehouse.fact_orders` | one order | `order_id` (PK), `customer_key`, `date_key`, `purchase_ts`, `delivered_ts`, `estimated_ts`, `delivery_days`, `days_vs_estimate`, `is_late`, `item_lines`, `product_revenue`, `freight_revenue`, `gmv`, `payment_total`, `max_installments`, `primary_payment_type`, `review_score`, `customer_state`, `seller_state_main` |
| `warehouse.fact_order_items` | one order line | (`order_id`,`order_item_id`) PK, `product_key`, `seller_key`, `category_en`, `price`, `freight_value`, `line_total` |
| `warehouse.fact_payments` | one payment | `order_id`, `payment_sequential`, `payment_type`, `installments`, `payment_value` |
| `warehouse.fact_reviews` | one review | `review_id`, `order_id`, `review_score`, `has_comment`, `comment_length` |
| `warehouse.dim_customer` | one person | `customer_key` (`customer_unique_id`), `order_accounts`, `city`, `state`, `zip_prefix` |
| `warehouse.dim_product` | one product | `product_key`, `category_pt`, `category_en`, `weight_g`, `volume_cm3`, `photos_qty` |
| `warehouse.dim_seller` | one seller | `seller_key`, `zip_prefix`, `city`, `state` |
| `warehouse.dim_geo` | one zip prefix | `zip_prefix`, `lat`, `lng`, `state`, `points` |
| `warehouse.dim_date` | one day | `date_key`, `year`, `quarter`, `month`, `iso_dow`, `year_month`, `is_weekend` |

## Definitions that decide the numbers

| Term | Definition |
|---|---|
| Revenue | sum of item price (excludes freight) |
| GMV | item price + freight |
| AOV | revenue / orders |
| Late | `delivered_ts > estimated_ts` |
| Repeat customer | more than one order in the window |
| Customer | `customer_unique_id` (a person), not `customer_id` (an order account) |
| Analysis window | 2017-01-01 .. 2018-08-31 |

## Synthetic tables

See `synthetic_extensions.md` in this folder.
