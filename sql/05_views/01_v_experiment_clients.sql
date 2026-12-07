-- One row per labelled experiment client: treatment, outcome and every pre-period feature.
-- The single source for the readout, the benchmark scenarios and Power BI.

CREATE OR REPLACE VIEW mart.v_experiment_clients AS
SELECT
    e.client_key,
    e.client_id,
    e.treatment_flg,
    e.target,
    f.gender,
    f.age,
    f.age_band,
    f.redeemed_by_ref_date,
    f.days_since_first_issue,
    f.days_since_first_purchase,
    f.recency_days,
    f.frequency,
    f.frequency_30d,
    f.frequency_90d,
    f.monetary,
    f.monetary_30d,
    f.monetary_90d,
    f.avg_receipt_value,
    f.median_receipt_value,
    f.avg_basket_size,
    f.avg_days_between_receipts,
    f.points_received,
    f.points_spent,
    f.share_receipts_points_spent,
    f.store_count,
    f.own_brand_share,
    f.alcohol_share,
    e.split
FROM mart.fact_experiment AS e
INNER JOIN mart.client_features AS f ON e.client_key = f.client_key;
