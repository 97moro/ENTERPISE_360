# Business Requirements - Aurora Commerce Group

## 1. Company profile (fictional frame)

| Item | Definition |
|---|---|
| Name | Aurora Commerce Group |
| Model | Marketplace: third-party sellers list, Aurora takes commission, owns the customer relationship and the delivery promise |
| Revenue streams | Marketplace commission on item value; freight charged to customer; advertising placement (simulated) |
| Markets | Brazil, 27 states, concentrated in SP/RJ/MG |
| Customer segments | One-time buyers (97%), repeat buyers (3.1%), high-value buyers |
| Product scope | 71 categories, 32,951 products, 3,095 sellers |
| Operations | Seller handover -> carrier -> customer; promise date set at checkout |
| Data reality | Transactions are the real Olist dataset; costs, marketing and returns are synthetic |

## 2. Strategic objectives

1. Grow revenue without buying every new customer from scratch.
2. Protect satisfaction by fixing delivery where it breaks.
3. Reduce dependence on a small number of sellers and categories.
4. Make every headline number traceable to a query.

## 3. Strategic KPIs

Product revenue, GMV, orders, customers, AOV, items sold, repeat customer rate,
late delivery rate, average delivery days, average review score, freight share of GMV,
gross margin (synthetic cost), contribution margin (synthetic), ROAS (synthetic).

## 4. Business questions (34, each answered by a SQL file)

### Executive (5)
1. What are the headline KPIs for the period? `sql/executive/01_executive_kpis.sql`
2. How much of the order book never reaches the customer? `02_order_status.sql`
3. What would hurt the business most if it went wrong tomorrow? `03_business_risks.sql`
4. Where can growth come from without buying it? `04_growth_opportunities.sql`
5. How do headline KPIs move month by month? `05_kpi_trends.sql`

### Sales (5)
6. How is revenue trending, and is growth fading? `sql/sales/01_monthly_revenue.sql`
7. Which categories drive year-over-year growth? `02_category_growth.sql`
8. Which days of the week carry demand? `03_weekday_hour_pattern.sql`
9. Which hours carry order volume? `04_hourly_demand.sql`
10. How concentrated is revenue across categories? `05_revenue_concentration.sql`

### Customers (6)
11. Which customer segments exist and what is each worth? `sql/customers/01_rfm_segments.sql`
12. Do acquired customers come back in later months? `02_cohort_retention.sql`
13. How rare is a repeat purchase? `03_repeat_purchase_behaviour.sql`
14. If a customer buys twice, how soon? `04_time_to_second_order.sql`
15. Does a late first delivery cost us the second purchase? `05_late_delivery_and_retention.sql`
16. Which states give the most value per customer? `06_state_penetration.sql`

### Products (6)
17. Which categories carry revenue and how well do they deliver? `sql/products/01_category_performance.sql`
18. How few products produce 80% of revenue? `02_product_pareto.sql`
19. Which products earn the most and are they healthy? `03_top_products.sql`
20. Which categories are bought together? `04_cross_sell_pairs.sql`
21. Where in the price range is demand strongest? `05_price_bands.sql`
22. Which categories combine revenue with poor delivery? `06_category_quality.sql`

### Finance (6)
23. How do customers pay? `sql/finance/01_payment_mix.sql`
24. Do instalments lift order value or risk? `02_installments.sql`
25. What does each month contribute after cost and marketing? `03_monthly_financials.sql`
26. Which categories actually make money? `04_product_profitability.sql`
27. Which channel returns the most per real spent? `05_channel_roas.sql`
28. How much do returns cost and why? `06_returns_impact.sql`

### Supply chain (6)
29. Are we meeting the delivery promise over time? `sql/logistics/01_delivery_performance.sql`
30. What does lateness cost in satisfaction? `02_late_vs_reviews.sql`
31. Where is delivery risk concentrated? `03_state_performance.sql`
32. Which sellers carry the business and which break promises? `04_seller_scorecards.sql`
33. How early or late do orders land? `05_delay_distribution.sql`
34. Where in the fulfilment chain is time lost? `06_fulfilment_funnel.sql`
