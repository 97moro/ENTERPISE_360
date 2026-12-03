-- Business question: which marketing channel returns the most revenue per unit spent?
-- NOTE: spend and attribution are SYNTHETIC; revenue is real.
SELECT channel, spend_synthetic, clicks, ctr_pct, cpc, attributed_revenue, roas,
       includes_synthetic_figures
FROM marts.mart_channel_performance
ORDER BY roas DESC;
