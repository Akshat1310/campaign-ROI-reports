-- Hillstrom Scenario A in SQL, a cross-check of the Python replication (docs/decisions.md
-- D29, D31, D33). For each e-mail campaign and three customer groups (targeted by the
-- top-30% rule, within 5 percentile points of the cut-off, everyone): the experimental
-- effect on visits with a Wald 95% interval, the naive comparison a report without a control
-- group would make, and attributed vs incremental visitors.

WITH campaigns AS (
    SELECT
        k.campaign,
        t.visit,
        t.targeted_a,
        t.spend_percentile,
        t.cutoff_percentile,
        (t.arm = k.campaign) AS emailed_in_campaign
    FROM mart.v_hillstrom_targeting_a AS t
    CROSS JOIN (VALUES ('mens'), ('womens')) AS k (campaign)
    WHERE t.arm IN (k.campaign, 'control')
),

groups AS (
    SELECT
        campaign,
        'targeted (top 30% by 12-month spend)' AS customer_group,
        emailed_in_campaign,
        visit
    FROM campaigns
    WHERE targeted_a

    UNION ALL

    SELECT
        campaign,
        'within 5 points of cut-off' AS customer_group,
        emailed_in_campaign,
        visit
    FROM campaigns
    WHERE ABS(spend_percentile - cutoff_percentile) < 5

    UNION ALL

    SELECT
        campaign,
        'all customers' AS customer_group,
        emailed_in_campaign,
        visit
    FROM campaigns
),

arm_rates AS (
    SELECT
        campaign,
        customer_group,
        COUNT(*) FILTER (WHERE emailed_in_campaign) AS n_email,
        COUNT(*) FILTER (WHERE NOT emailed_in_campaign) AS n_control,
        SUM(visit) FILTER (WHERE emailed_in_campaign) AS visitors_email,
        AVG(visit::DOUBLE PRECISION) FILTER (WHERE emailed_in_campaign) AS rate_email,
        AVG(visit::DOUBLE PRECISION) FILTER (WHERE NOT emailed_in_campaign) AS rate_control
    FROM groups
    GROUP BY campaign, customer_group
),

-- What a report with no control group sees: e-mailed targeted customers against
-- untargeted customers who got no e-mail.
naive AS (
    SELECT
        campaign,
        AVG(visit::DOUBLE PRECISION) FILTER (
            WHERE emailed_in_campaign AND targeted_a
        ) - AVG(visit::DOUBLE PRECISION) FILTER (
            WHERE NOT emailed_in_campaign AND NOT targeted_a
        ) AS naive_diff
    FROM campaigns
    GROUP BY campaign
)

SELECT
    r.campaign,
    r.customer_group,
    r.n_email,
    r.n_control,
    r.visitors_email AS attributed_visitors,
    100 * r.rate_email AS rate_email_pct,
    100 * r.rate_control AS rate_control_pct,
    100 * (r.rate_email - r.rate_control) AS effect_pp,
    100 * (
        r.rate_email - r.rate_control - 1.959964 * SQRT(
            r.rate_email * (1 - r.rate_email) / r.n_email
            + r.rate_control * (1 - r.rate_control) / r.n_control
        )
    ) AS ci_low_pp,
    100 * (
        r.rate_email - r.rate_control + 1.959964 * SQRT(
            r.rate_email * (1 - r.rate_email) / r.n_email
            + r.rate_control * (1 - r.rate_control) / r.n_control
        )
    ) AS ci_high_pp,
    CASE
        WHEN r.customer_group LIKE 'targeted%' THEN 100 * n.naive_diff
    END AS naive_report_pp,
    (r.rate_email - r.rate_control) * r.n_email AS incremental_visitors,
    r.visitors_email / ((r.rate_email - r.rate_control) * r.n_email) AS attributed_per_incremental
FROM arm_rates AS r
INNER JOIN naive AS n ON r.campaign = n.campaign
ORDER BY r.campaign, r.n_email;
