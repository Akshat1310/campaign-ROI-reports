-- Hillstrom randomization check and readout (docs/decisions.md D28).
-- First result: sample-ratio check of the three arms against equal thirds. With 2 degrees
-- of freedom the chi-square p-value is exactly exp(-chi2 / 2).
-- Second result: effect of each e-mail on visit, conversion and spend against the shared
-- control arm, difference in means with an unpooled (Welch) standard error and 95% interval.

WITH arm_sizes AS (
    SELECT
        arm,
        COUNT(*) AS n,
        SUM(COUNT(*)) OVER () AS n_total
    FROM mart.v_hillstrom_customers
    GROUP BY arm
)

SELECT
    SUM(n) AS n_total,
    MAX(n) FILTER (WHERE arm = 'mens') AS n_mens,
    MAX(n) FILTER (WHERE arm = 'womens') AS n_womens,
    MAX(n) FILTER (WHERE arm = 'control') AS n_control,
    SUM(POWER(n - n_total / 3.0, 2) / (n_total / 3.0)) AS srm_chi2,
    EXP(-SUM(POWER(n - n_total / 3.0, 2) / (n_total / 3.0)) / 2) AS srm_p_value
FROM arm_sizes;

WITH long AS (
    SELECT
        c.arm,
        o.outcome,
        o.value
    FROM mart.v_hillstrom_customers AS c
    CROSS JOIN LATERAL (
        VALUES
            ('visit', c.visit::DOUBLE PRECISION),
            ('conversion', c.conversion::DOUBLE PRECISION),
            ('spend', c.spend)
    ) AS o (outcome, value)
),

arm_stats AS (
    SELECT
        arm,
        outcome,
        COUNT(*) AS n,
        AVG(value) AS mean_value,
        VAR_SAMP(value) AS var_value
    FROM long
    GROUP BY arm, outcome
),

effects AS (
    SELECT
        e.arm AS campaign,
        e.outcome,
        e.n AS n_email,
        c.n AS n_control,
        e.mean_value AS mean_email,
        c.mean_value AS mean_control,
        e.mean_value - c.mean_value AS effect,
        SQRT(e.var_value / e.n + c.var_value / c.n) AS se
    FROM arm_stats AS e
    INNER JOIN arm_stats AS c
        ON e.outcome = c.outcome AND c.arm = 'control'
    WHERE e.arm <> 'control'
)

SELECT
    campaign,
    outcome,
    n_email,
    n_control,
    mean_email,
    mean_control,
    effect,
    se,
    effect - 1.959964 * se AS ci_low,
    effect + 1.959964 * se AS ci_high,
    effect / mean_control AS relative_lift
FROM effects
ORDER BY campaign, outcome;
