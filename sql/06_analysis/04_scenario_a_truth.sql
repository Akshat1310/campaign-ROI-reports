-- Scenario A, computed in SQL as a cross-check of the Python benchmark (docs/decisions.md
-- D17, D21, D24). For three groups of clients (targeted by the top-30% rule, within 5
-- percentile points of the cut-off, everyone) it gives the experimental effect (difference
-- in purchase rates between the random arms, with a Wald 95% interval), the naive
-- comparison a report without a control group would make, and attributed vs incremental
-- buyers.

WITH groups AS (
    SELECT
        'targeted (top 3 spend deciles)' AS client_group,
        treatment_flg,
        target,
        avg_receipt_value
    FROM mart.v_targeting_scenario_a
    WHERE targeted_a

    UNION ALL

    SELECT
        'within 5 points of cut-off' AS client_group,
        treatment_flg,
        target,
        avg_receipt_value
    FROM mart.v_targeting_scenario_a
    WHERE ABS(spend_percentile - 70) < 5

    UNION ALL

    SELECT
        'all clients' AS client_group,
        treatment_flg,
        target,
        avg_receipt_value
    FROM mart.v_targeting_scenario_a
),

arm_rates AS (
    SELECT
        client_group,
        COUNT(*) FILTER (WHERE treatment_flg = 1) AS n_sms,
        COUNT(*) FILTER (WHERE treatment_flg = 0) AS n_control,
        SUM(target) FILTER (WHERE treatment_flg = 1) AS buyers_sms,
        AVG(target::DOUBLE PRECISION) FILTER (WHERE treatment_flg = 1) AS rate_sms,
        AVG(target::DOUBLE PRECISION) FILTER (WHERE treatment_flg = 0) AS rate_control
    FROM groups
    GROUP BY client_group
),

-- What a report with no control group sees: the SMS arm's targeted clients against the
-- control arm's untargeted clients.
naive AS (
    SELECT
        AVG(target::DOUBLE PRECISION) FILTER (
            WHERE treatment_flg = 1 AND targeted_a
        ) - AVG(target::DOUBLE PRECISION) FILTER (
            WHERE treatment_flg = 0 AND NOT targeted_a
        ) AS naive_diff
    FROM mart.v_targeting_scenario_a
)

SELECT
    r.client_group,
    r.n_sms,
    r.n_control,
    r.buyers_sms AS attributed_buyers,
    100 * r.rate_sms AS rate_sms_pct,
    100 * r.rate_control AS rate_control_pct,
    100 * (r.rate_sms - r.rate_control) AS effect_pp,
    100 * (
        r.rate_sms - r.rate_control - 1.959964 * SQRT(
            r.rate_sms * (1 - r.rate_sms) / r.n_sms
            + r.rate_control * (1 - r.rate_control) / r.n_control
        )
    ) AS ci_low_pp,
    100 * (
        r.rate_sms - r.rate_control + 1.959964 * SQRT(
            r.rate_sms * (1 - r.rate_sms) / r.n_sms
            + r.rate_control * (1 - r.rate_control) / r.n_control
        )
    ) AS ci_high_pp,
    CASE WHEN r.client_group = 'targeted (top 3 spend deciles)' THEN 100 * n.naive_diff END
        AS naive_report_pp,
    (r.rate_sms - r.rate_control) * r.n_sms AS incremental_buyers,
    r.buyers_sms / ((r.rate_sms - r.rate_control) * r.n_sms) AS attributed_per_incremental
FROM arm_rates AS r
CROSS JOIN naive AS n
ORDER BY r.n_sms;
