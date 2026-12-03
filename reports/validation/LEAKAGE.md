# Leakage and split-integrity checks

Generated: 2026-12-02T17:27:33

| Check | Status | Detail |
|---|---|---|
| split:delivery_risk | PASS | train ends 2018-04-30 23:47:26 / test starts 2018-05-01 00:02:11 |
| split:churn_prediction | SKIP | no period metadata |
| split:clv_estimation | SKIP | no period metadata |
| columns:delivery_risk | PASS | 35 columns in marts.mart_delivery_features_v2 |
| columns:churn_prediction | PASS | 19 columns in marts.mart_churn_features_v2 |
| columns:clv_estimation | PASS | 19 columns in marts.mart_churn_features_v2 |
| features:delivery_risk | PASS | no outcome column in a feature list |
| features:churn_prediction | PASS | no outcome column in a feature list |
| features:clv_estimation | PASS | no outcome column in a feature list |
| causal_history | PASS | 25 sampled orders recomputed; 0 mismatches |
| first_order_only | PASS | 0 customers whose feature row is not their first order |
| split_disjoint | PASS | 0 orders on both sides of the delivery split |
