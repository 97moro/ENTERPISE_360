-- Business question: how much revenue do returns cost, and why do they happen?
-- NOTE: returns are SYNTHETIC, generated with a probability tied to lateness and low scores.
SELECT reason, returns, refunds, share_pct, includes_synthetic_figures
FROM marts.mart_returns_by_reason
ORDER BY returns DESC;
