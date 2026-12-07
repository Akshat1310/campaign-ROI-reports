-- Bias, RMSE and 95% CI coverage of every estimator in every targeting scenario, X5 and both
-- Hillstrom campaigns (D22, D23, D27, D32). All in percentage points.
-- Every method is scored against the targeted group's experimental effect (ATT); the RD
-- estimators are also scored against the effect near the cut-off, which is what RD estimates.
-- The bias interval uses the spread of (estimate - truth recomputed in the same resample).

CREATE OR REPLACE VIEW report.v_pbi_benchmark_scores AS
WITH truth AS (
    SELECT
        dataset,
        campaign,
        scenario,
        MAX(estimate) FILTER (WHERE truth = 'ATT') AS truth_att,
        MAX(estimate) FILTER (WHERE truth = 'near cut-off') AS truth_band
    FROM report.benchmark_truth
    GROUP BY dataset, campaign, scenario
),

-- D23: 0.5 pp in X5. D32: 15% of each Hillstrom campaign's overall visit effect.
bias_limit AS (
    SELECT
        'X5' AS dataset,
        'sms' AS campaign,
        0.5::DOUBLE PRECISION AS bias_limit_pp
    UNION ALL
    SELECT
        'Hillstrom' AS dataset,
        campaign,
        0.15 * 100 * estimate AS bias_limit_pp
    FROM report.hillstrom_readout
    WHERE outcome = 'visit' AND method = 'difference (Wald)'
),

draws AS (
    SELECT
        d.dataset,
        d.campaign,
        d.scenario,
        d.method,
        d.estimate,
        d.se,
        d.ci_low,
        d.ci_high,
        t.truth_att,
        t.truth_band,
        dt.truth_att AS draw_truth_att,
        dt.truth_band AS draw_truth_band
    FROM report.benchmark_draws AS d
    INNER JOIN truth AS t
        ON d.dataset = t.dataset AND d.campaign = t.campaign AND d.scenario = t.scenario
    INNER JOIN report.benchmark_draw_truths AS dt
        ON
            d.dataset = dt.dataset
            AND d.campaign = dt.campaign
            AND d.scenario = dt.scenario
            AND d.draw = dt.draw
),

scored AS (
    SELECT
        dataset,
        campaign,
        scenario,
        method,
        'ATT' AS scored_against,
        estimate,
        se,
        ci_low,
        ci_high,
        truth_att AS truth,
        draw_truth_att AS draw_truth
    FROM draws
    UNION ALL
    SELECT
        dataset,
        campaign,
        scenario,
        method,
        'near cut-off' AS scored_against,
        estimate,
        se,
        ci_low,
        ci_high,
        truth_band AS truth,
        draw_truth_band AS draw_truth
    FROM draws
    WHERE method LIKE 'regression discontinuity%'
),

agg AS (
    SELECT
        dataset,
        campaign,
        scenario,
        method,
        scored_against,
        COUNT(*) AS draws,
        MAX(truth) AS truth,
        AVG(estimate) AS mean_estimate,
        AVG(estimate - truth) AS bias,
        SQRT(AVG(POWER(estimate - truth, 2))) AS rmse,
        -- a draw with no interval counts as not covering the truth
        AVG(COALESCE(ci_low <= truth AND truth <= ci_high, FALSE)::INTEGER) AS coverage,
        AVG(se) AS mean_se,
        STDDEV_SAMP(estimate - draw_truth) AS bias_se
    FROM scored
    GROUP BY dataset, campaign, scenario, method, scored_against
)

SELECT
    a.dataset,
    a.campaign,
    a.scenario,
    a.method,
    a.scored_against,
    a.draws,
    b.bias_limit_pp,
    a.dataset || CASE WHEN a.dataset = 'Hillstrom' THEN ' ' || a.campaign ELSE '' END
        AS experiment,
    a.method LIKE 'regression discontinuity%' AS is_rd,
    100 * a.truth AS truth_pp,
    100 * a.mean_estimate AS mean_estimate_pp,
    100 * a.bias AS bias,
    100 * (a.bias - 1.959963984540054 * a.bias_se) AS bias_ci_low,
    100 * (a.bias + 1.959963984540054 * a.bias_se) AS bias_ci_high,
    100 * a.rmse AS rmse,
    100 * a.coverage AS coverage,
    100 * a.mean_se AS mean_se_pp,
    ABS(100 * a.bias) <= b.bias_limit_pp AND 100 * a.coverage >= 90 AS acceptable,
    -- D27: a bias is real only if its interval excludes 0
    a.bias - 1.959963984540054 * a.bias_se > 0
    OR a.bias + 1.959963984540054 * a.bias_se < 0 AS bias_is_real
FROM agg AS a
INNER JOIN bias_limit AS b ON a.dataset = b.dataset AND a.campaign = b.campaign;
