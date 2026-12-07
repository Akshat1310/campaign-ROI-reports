-- Effect of the SMS in each pre-registered segment (docs/decisions.md D37), with the
-- unpooled Wald standard error. The seven families are unpivoted with a lateral VALUES list,
-- so one GROUP BY covers every segment. Notebook 04 checks this against the Python result.

WITH segment_rows AS (
    SELECT
        s.treatment_flg,
        s.target,
        f.family,
        f.level
    FROM mart.v_experiment_segments AS s
    CROSS JOIN LATERAL (
        VALUES
            ('spend_90d_quintile', s.spend_90d_quintile),
            ('receipts_90d_band', s.receipts_90d_band),
            ('receipt_value_quintile', s.receipt_value_quintile),
            ('age_band', s.age_band),
            ('gender', s.gender),
            ('card_tenure_tertile', s.card_tenure_tertile),
            ('redeemed_points', s.redeemed_points)
    ) AS f (family, level)
),

arms AS (
    SELECT
        family,
        level,
        COUNT(*) FILTER (WHERE treatment_flg = 1) AS n_sms,
        COUNT(*) FILTER (WHERE treatment_flg = 0) AS n_control,
        AVG(target) FILTER (WHERE treatment_flg = 1) AS rate_sms,
        AVG(target) FILTER (WHERE treatment_flg = 0) AS rate_control,
        VAR_SAMP(target) FILTER (WHERE treatment_flg = 1) AS var_sms,
        VAR_SAMP(target) FILTER (WHERE treatment_flg = 0) AS var_control
    FROM segment_rows
    GROUP BY family, level
)

SELECT
    family,
    level,
    n_sms,
    n_control,
    rate_sms,
    rate_control,
    rate_sms - rate_control AS effect,
    SQRT(var_sms / n_sms + var_control / n_control) AS se
FROM arms
ORDER BY family, level;
