-- Randomization check 2 and the primary readout (docs/decisions.md D11, D13).
-- SRM: chi-square goodness-of-fit of the arm sizes against 50/50 (1 degree of freedom,
-- so p = erfc(sqrt(chi2 / 2))). Readout: purchase rate by arm, their difference, and a
-- 95% Wald interval with the unpooled standard error.

WITH arms AS (
    SELECT
        COUNT(*) AS n,
        COUNT(*) FILTER (WHERE treatment_flg = 1) AS n_sms,
        COUNT(*) FILTER (WHERE treatment_flg = 0) AS n_control,
        SUM(target) FILTER (WHERE treatment_flg = 1) AS buyers_sms,
        SUM(target) FILTER (WHERE treatment_flg = 0) AS buyers_control
    FROM mart.fact_experiment
),

rates AS (
    SELECT
        n,
        n_sms,
        n_control,
        buyers_sms,
        buyers_control,
        buyers_sms::DOUBLE PRECISION / n_sms AS rate_sms,
        buyers_control::DOUBLE PRECISION / n_control AS rate_control,
        -- each arm's observed minus expected count, squared, over expected (expected = n / 2)
        (
            POWER(n_sms - n / 2.0, 2) + POWER(n_control - n / 2.0, 2)
        ) / (n / 2.0) AS srm_chi2
    FROM arms
),

effect AS (
    SELECT
        *,
        rate_sms - rate_control AS ate,
        SQRT(
            rate_sms * (1 - rate_sms) / n_sms + rate_control * (1 - rate_control) / n_control
        ) AS se
    FROM rates
)

SELECT
    n,
    n_sms,
    n_control,
    srm_chi2,
    buyers_sms,
    buyers_control,
    ROUND(100.0 * n_sms / n, 3) AS sms_share_pct,
    ERFC(SQRT(srm_chi2 / 2)) AS srm_p_value,
    ERFC(SQRT(srm_chi2 / 2)) >= 0.001 AS srm_ok,
    100 * rate_sms AS rate_sms_pct,
    100 * rate_control AS rate_control_pct,
    100 * ate AS ate_pp,
    100 * se AS se_pp,
    100 * (ate - 1.959964 * se) AS ci_low_pp,
    100 * (ate + 1.959964 * se) AS ci_high_pp,
    ERFC(ABS(ate / se) / SQRT(2)) AS p_value
FROM effect;
