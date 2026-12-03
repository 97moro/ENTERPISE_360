-- Business question: which data checks pass, and which need a human look?
SELECT area, check_name, metric_value, expected_value, unit, difference, status, severity
FROM marts.mart_data_quality
ORDER BY CASE status WHEN 'review' THEN 0 ELSE 1 END, area, check_name;
