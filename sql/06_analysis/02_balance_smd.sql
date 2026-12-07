-- Randomization check 1 (docs/decisions.md D11, D12): standardized mean difference of every
-- pre-period covariate between the SMS and control arms. Category levels enter as 0/1
-- indicators, so their means are proportions. Passes if every |SMD| < 0.1.

WITH long AS (
    SELECT
        c.treatment_flg,
        v.covariate,
        v.value
    FROM mart.v_experiment_clients AS c
    CROSS JOIN LATERAL (
        VALUES
            ('recency_days', c.recency_days::DOUBLE PRECISION),
            ('frequency', c.frequency),
            ('frequency_30d', c.frequency_30d),
            ('frequency_90d', c.frequency_90d),
            ('monetary', c.monetary),
            ('monetary_30d', c.monetary_30d),
            ('monetary_90d', c.monetary_90d),
            ('avg_receipt_value', c.avg_receipt_value),
            ('median_receipt_value', c.median_receipt_value),
            ('avg_basket_size', c.avg_basket_size),
            ('avg_days_between_receipts', c.avg_days_between_receipts),
            ('avg_days_between_receipts missing', (c.avg_days_between_receipts IS NULL)::INTEGER),
            ('points_received', c.points_received),
            ('points_spent', c.points_spent),
            ('share_receipts_points_spent', c.share_receipts_points_spent),
            ('store_count', c.store_count),
            ('own_brand_share', c.own_brand_share),
            ('alcohol_share', c.alcohol_share),
            ('product shares missing', (c.own_brand_share IS NULL)::INTEGER),
            ('days_since_first_issue', c.days_since_first_issue),
            ('days_since_first_purchase', c.days_since_first_purchase),
            ('redeemed_by_ref_date', c.redeemed_by_ref_date::INTEGER),
            ('gender = F', (c.gender = 'F')::INTEGER),
            ('gender = M', (c.gender = 'M')::INTEGER),
            ('gender = U', (c.gender = 'U')::INTEGER),
            ('age band 14-24', (c.age_band = '14-24')::INTEGER),
            ('age band 25-34', (c.age_band = '25-34')::INTEGER),
            ('age band 35-44', (c.age_band = '35-44')::INTEGER),
            ('age band 45-54', (c.age_band = '45-54')::INTEGER),
            ('age band 55-64', (c.age_band = '55-64')::INTEGER),
            ('age band 65+', (c.age_band = '65+')::INTEGER),
            ('age band unknown', (c.age_band = 'unknown')::INTEGER)
    ) AS v (covariate, value)
),

by_arm AS (
    SELECT
        covariate,
        AVG(value) FILTER (WHERE treatment_flg = 1) AS mean_sms,
        AVG(value) FILTER (WHERE treatment_flg = 0) AS mean_control,
        VAR_SAMP(value) FILTER (WHERE treatment_flg = 1) AS var_sms,
        VAR_SAMP(value) FILTER (WHERE treatment_flg = 0) AS var_control
    FROM long
    GROUP BY covariate
)

SELECT
    covariate,
    mean_sms,
    mean_control,
    (mean_sms - mean_control) / NULLIF(SQRT((var_sms + var_control) / 2), 0) AS smd,
    ABS((mean_sms - mean_control) / NULLIF(SQRT((var_sms + var_control) / 2), 0)) < 0.1 AS ok
FROM by_arm
ORDER BY ABS((mean_sms - mean_control) / NULLIF(SQRT((var_sms + var_control) / 2), 0)) DESC;
