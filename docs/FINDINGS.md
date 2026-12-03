# Findings

All numbers below come from the PostgreSQL marts and can be reproduced with
`make queries` (results in `data/processed/query_results/`). Window: 2017-01-01 to
2018-08-31.

## 1. Growth is bought, not earned

Revenue grew from R$120k in Jan 2017 to R$855k in Aug 2018 (R$6.16M in 2017 vs R$7.39M
in the first eight months of 2018). Behind that, **only 3.1% of customers ever order
twice** (2,975 of 95,774) and month-1 cohort retention is around **0.3%**.

Implication: every month's revenue is re-bought. Retention work has no existing engine
to improve - it has to be built, starting with the first repeat window (most second
orders happen within 90 days).

## 2. A late first delivery costs the second order

Customers whose first order arrived late repeated at **2.96%** versus **3.81%** for
on-time customers, with first reviews of **2.41 vs 4.27**. A 22% relative drop in repeat
rate is the cheapest retention lever available: fix the first delivery.

## 3. Delivery risk is geographic, not random

| State | Revenue share | Late rate | Avg days |
|---|---|---|---|
| SP | 38.4% | 5.9% | 8.7 |
| RJ | 13.4% | 13.5% | 15.2 |
| MG | 11.7% | 5.6% | 11.9 |
| BA | 3.8% | 14.1% | 19.3 |
| AL | 0.6% | 24.0% | 24.5 |

RJ alone is 13.4% of revenue running at more than twice SP's late rate.

## 4. The promise is padded by about 12 days

Orders are promised in **24.3 days** and delivered in **12.5**. The 8.1% late rate is
achieved partly by over-promising, which costs conversion. Tightening the promise in
states that consistently beat it (SP, MG, PR) is a growth lever, not just an ops one.

## 5. Revenue is concentrated

- **25.9%** of products produce **80%** of revenue
- the top **10%** of sellers carry **67.4%** of revenue
- the top **3** categories carry **25.8%** (health_beauty 9.3%, watches_gifts 8.9%,
  bed_bath_table 7.7%)

Implication: seller churn is a revenue event, not an account-management detail.

## 6. Late delivery is the satisfaction killer

Late orders average **2.57/5** versus **4.29** on time; **54%** of late orders score 1-2
against 9.2% of on-time orders. No other factor in this dataset moves review scores
that much.

## 7. Payment behaviour

75.4% credit card (68% of those with instalments), 19.9% boleto, 3.2% voucher,
1.5% debit. Instalment orders carry higher order values, and boleto customers pay
full price up front - two very different demand levers.

## 8. Returns and margins (synthetic)

With simulated costs: gross margin ~30%, contribution margin after marketing and
refunds ~12-15% of revenue, returns 2.65% of lines, and late deliveries are
over-represented among returns by construction. These are **assumptions**, useful for
demonstrating the analysis path, not evidence about the real company.
