-- Pre-registered segments (docs/decisions.md D37): one row per labelled client with the
-- level of each of the seven segment families. Q1 is the lowest quintile, Q5 the highest;
-- quintile ties are broken by client_key so every client gets exactly one level.

CREATE OR REPLACE VIEW mart.v_experiment_segments AS
SELECT
    client_key,
    treatment_flg,
    target,
    split,
    age_band,
    gender,
    'Q' || NTILE(5) OVER (ORDER BY monetary_90d, client_key) AS spend_90d_quintile,
    CASE
        WHEN frequency_90d <= 5 THEN '1: 5 or fewer'
        WHEN frequency_90d <= 10 THEN '2: 6-10'
        WHEN frequency_90d <= 15 THEN '3: 11-15'
        WHEN frequency_90d <= 24 THEN '4: 16-24'
        ELSE '5: 25 or more'
    END AS receipts_90d_band,
    'Q' || NTILE(5) OVER (ORDER BY avg_receipt_value, client_key) AS receipt_value_quintile,
    CASE
        WHEN days_since_first_issue < 369 THEN '1: under 369 days'
        WHEN days_since_first_issue <= 583 THEN '2: 369-583 days'
        ELSE '3: over 583 days'
    END AS card_tenure_tertile,
    CASE WHEN redeemed_by_ref_date THEN 'yes' ELSE 'no' END AS redeemed_points
FROM mart.v_experiment_clients;
