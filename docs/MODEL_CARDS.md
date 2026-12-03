# Model cards (V2)

Every model is trained by a script in `src/`, evaluated with expanding-window
cross-validation **and** a time-based holdout, and writes `metrics.json` plus
`model_card.json` into its own directory. `models/registry.json` is generated
from those files.

Read the status column before the score: a weak model that is labelled weak is
useful; a weak model presented as strong is a liability.

| Model | Task | Status | Headline |
|---|---|---|---|
| Delivery risk | classification | **production** | ROC AUC 0.737, 3.1x lift in the top decile |
| Repeat propensity | classification | experimental | AUC 0.580, 1.5x lift - not enough to target on |
| Customer value (180d) | regression | ranking-only | worse than predicting zero on MAE |
| Segmentation | clustering | production | k=2 optimal, k=5 forced and labelled |
| Weekly revenue forecast | forecasting | production | 4-week mean beats the GBM |
| Category demand | forecasting | production | per-category winner, mixed methods |

## 1. Delivery delay risk - `src/machine_learning/train_delivery_risk.py`

| | |
|---|---|
| Business problem | Flag orders that will miss the promised date while there is time to act |
| Target | `is_late` = delivered after the promised date (delivered orders only) |
| Features (shipped) | promised window, order value, freight, lines, sellers, instalments, purchase month/weekday/hour, customer state, seller state, category, payment type, same-state |
| Features tested, rejected | haversine distance (no gain), seller/route/category historical late rates (gain in CV, loss out of time) |
| Excluded | delivery timestamps, review score, order status, shipping timestamps |
| Validation | expanding CV (3 folds) + holdout 2018-05-01 → 2018-08-31 |
| Result | holdout ROC AUC **0.737**, AP 0.151, Brier 0.055, KS 0.47 |
| Operating point | riskiest 10%: precision **18.8%**, recall **30.8%**, lift **3.08x** |
| Strongest signal | promised window (permutation importance 0.22), then customer state (0.04) |
| Calibration | close to the diagonal in the top three deciles; under-predicts in the lowest |
| Decision rule | a challenger replaces this model only if it wins every CV fold **and** its bootstrap holdout AUC difference excludes zero |
| Limits | delivered orders only (cancelled orders excluded by definition); no carrier, weather or warehouse-load data; the promise is a planning input, so part of the signal is promise policy; history features are unstable across eras; cost ratios in the threshold table are assumptions |

## 2. Repeat-purchase propensity - `churn_prediction.py`

| | |
|---|---|
| Business problem | Which newly acquired customers look like repeaters |
| Target | second order within 180 days of the first |
| Features | first-order value, freight, lines, instalments, calendar, promised window, state, category, payment type (+ distance in a tested variant) |
| Validation | expanding CV (3 folds) + holdout from 2018-02-01 |
| Result | AUC **0.580**, AP 0.046, top-decile lift **1.51x**; logistic baseline 0.587 holdout / 0.555 CV |
| Decision | **not shipped.** Top-decile lift below 2.0 on a 3.3% base cannot support individual targeting |
| Honest use | a weak ranking signal inside an experiment; use RFM segments for targeting |
| Why weak | 97% of customers never repeat; first-order attributes carry almost no signal about a second purchase |
| Limits | a true churn model needs an active-account concept this marketplace does not have; 180 days is an arbitrary horizon; no campaign data to measure uplift |

## 3. Customer value, 180 days - `clv_estimation.py`

| | |
|---|---|
| Target | revenue in the 180 days after the first order |
| Candidates | zero predictor, first-order value repeated, HGB direct, hurdle (P(repeat) × E[spend]) |
| Result | zero predictor MAE **R$4.50**; HGB direct 4.62; hurdle 7.01; "repeat first order" 126.00 |
| Ranking | top decile captures **20.5%** of future revenue (10% for random) |
| Decision | **ranking-only.** Never use the point estimate as a value forecast |
| Limits | 97% zeros; 180-day window is not lifetime; revenue-based, not profit-based; censoring for late cohorts |

## 4. Customer segmentation - `customer_segmentation.py`

| | |
|---|---|
| Method | KMeans on log-scaled recency / frequency / monetary |
| Result | k=2 optimal: silhouette **0.706**, Davies-Bouldin 0.63, Calinski-Harabasz 57,943 |
| Stability | adjusted Rand index 1.00 (k=2), 0.94 (k=5) across 5 bootstrap refits |
| Business cut | k=5 forced for marketing, named: high-value one-timers (28.3% of customers, 45.3% of revenue), mid-value one-timers (22.8% / 35.0%), recent low-value (27.2% / 8.7%), lapsed repeat (3.1% / 5.7%), dormant low-value (18.6% / 5.3%) |
| Honest read | the data genuinely has two groups; k=5 is a usable convenience, not the best statistical answer |
| Limits | 20-month window, not lifetime; KMeans assumes spherical clusters |

## 5. Weekly revenue forecast - `src/forecasting/sales_forecasting.py`

| | |
|---|---|
| Target | weekly revenue, 87 weeks of history |
| Evaluation | rolling origin, 4 folds × 12 weeks |
| Candidates | 4-week mean, damped Holt, last value, GBM on lags, seasonal naive |
| Result | **4-week mean 19.9%** mean WAPE; Holt 20.9%; last value 26.7%; GBM 27.1%; seasonal naive 37.5% |
| Production | the 4-week mean. The GBM is kept as an evaluated candidate, not shipped |
| Limits | one annual cycle; no marketing, price or holiday regressors; 2-6 week horizons only |

## 6. Category demand - `src/forecasting/demand_forecasting.py`

| | |
|---|---|
| Target | weekly units, top-10 categories |
| Evaluation | rolling origin, 3 folds × 8 weeks per category |
| Result | median WAPE 33.5% (GBM) vs 35.3% (4-week mean) vs 36.5% (last value) vs 56.8% (seasonal naive) |
| Winners | 4-week mean 4 categories, GBM 3, last value 3 |
| Production | the per-category winner; the registry lists the method per category |
| Limits | category level only (SKU series are too sparse); no promotion or stock history; re-run quarterly |
