-- Hillstrom Scenario A (docs/decisions.md D29): top 30% of the customer file by 12-month
-- spend. spend_percentile is the customer's position on the file (0-100), with tied amounts
-- sharing the lowest position of their group; the cut-off is the position of the customer
-- at 70% of the file, so customers who spent the same amount are never split.

CREATE OR REPLACE VIEW mart.v_hillstrom_targeting_a AS
WITH ranked AS (
    SELECT
        customer_key,
        spend_12m,
        100.0 * (RANK() OVER (ORDER BY spend_12m) - 1) / COUNT(*) OVER () AS spend_percentile,
        ROW_NUMBER() OVER (ORDER BY spend_12m, customer_key) AS spend_order,
        COUNT(*) OVER () AS n_customers
    FROM mart.v_hillstrom_customers
),

cutoff AS (
    -- The first customer of the top 30%: ordinal position ceil(0.7 n) + 1. Written as an
    -- aggregate so the planner knows it is exactly one row; a plain filter was estimated at
    -- 320 rows and re-scanned the ranking once per customer (minutes instead of milliseconds).
    SELECT MIN(spend_percentile) AS cutoff_percentile
    FROM ranked
    WHERE spend_order = CEIL(0.7 * n_customers) + 1
)

SELECT
    h.customer_key,
    h.arm,
    h.emailed,
    h.recency_months,
    h.spend_12m,
    h.spend_12m_band,
    h.visit,
    h.conversion,
    h.spend,
    r.spend_percentile,
    c.cutoff_percentile,
    r.spend_percentile >= c.cutoff_percentile AS targeted_a
FROM mart.v_hillstrom_customers AS h
INNER JOIN ranked AS r ON h.customer_key = r.customer_key
CROSS JOIN cutoff AS c;
