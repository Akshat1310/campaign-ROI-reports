-- One row per client: pre-period behaviour as of the reference date (docs/decisions.md D1).
-- Receipt-level measures come from fact_receipt and product-mix shares from
-- fact_purchase_line, so no receipt total is ever summed over its lines.

DROP TABLE IF EXISTS mart.client_features;
CREATE TABLE mart.client_features AS
WITH receipts AS (
    SELECT
        r.client_key,
        r.transaction_datetime,
        r.purchase_sum,
        r.points_received,
        r.points_spent,
        r.store_key,
        r.n_products,
        r.transaction_datetime >= sp.ref_date - INTERVAL '30 days' AS in_last_30d,
        r.transaction_datetime >= sp.ref_date - INTERVAL '90 days' AS in_last_90d,
        EXTRACT(
            EPOCH FROM r.transaction_datetime - LAG(r.transaction_datetime) OVER (
                PARTITION BY r.client_key
                ORDER BY r.transaction_datetime
            )
        ) / 86400.0 AS days_since_prev_receipt
    FROM mart.fact_receipt AS r
    CROSS JOIN clean.study_period AS sp
),

receipt_agg AS (
    SELECT
        client_key,
        COUNT(*) AS frequency,
        COUNT(*) FILTER (WHERE in_last_30d) AS frequency_30d,
        COUNT(*) FILTER (WHERE in_last_90d) AS frequency_90d,
        SUM(purchase_sum) AS monetary,
        COALESCE(SUM(purchase_sum) FILTER (WHERE in_last_30d), 0) AS monetary_30d,
        COALESCE(SUM(purchase_sum) FILTER (WHERE in_last_90d), 0) AS monetary_90d,
        AVG(purchase_sum) AS avg_receipt_value,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY purchase_sum) AS median_receipt_value,
        AVG(n_products) AS avg_basket_size,
        SUM(points_received) AS points_received,
        SUM(points_spent) AS points_spent,
        AVG((points_spent > 0)::INTEGER) AS share_receipts_points_spent,
        COUNT(DISTINCT store_key) AS store_count,
        -- NULL for clients with a single receipt
        AVG(days_since_prev_receipt) AS avg_days_between_receipts,
        MIN(transaction_datetime) AS first_purchase_at,
        MAX(transaction_datetime) AS last_purchase_at
    FROM receipts
    GROUP BY client_key
),

line_agg AS (
    SELECT
        f.client_key,
        SUM(f.amount_money + f.amount_points) AS line_amount,
        SUM(f.amount_money + f.amount_points) FILTER (
            WHERE p.is_own_trademark
        ) AS own_brand_amount,
        SUM(f.amount_money + f.amount_points) FILTER (WHERE p.is_alcohol) AS alcohol_amount
    FROM mart.fact_purchase_line AS f
    INNER JOIN mart.dim_product AS p ON f.product_key = p.product_key
    GROUP BY f.client_key
)

SELECT
    c.client_key,
    c.client_id,
    c.gender,
    c.age,
    c.age_band,
    c.redeemed_by_ref_date,
    c.in_experiment,
    sp.ref_date::DATE - c.first_issue_date::DATE AS days_since_first_issue,
    sp.ref_date::DATE - ra.first_purchase_at::DATE AS days_since_first_purchase,
    sp.ref_date::DATE - ra.last_purchase_at::DATE AS recency_days,
    ra.frequency,
    ra.frequency_30d,
    ra.frequency_90d,
    ra.monetary,
    ra.monetary_30d,
    ra.monetary_90d,
    ra.avg_receipt_value,
    ra.median_receipt_value,
    ra.avg_basket_size,
    ra.avg_days_between_receipts,
    ra.points_received,
    ra.points_spent,
    ra.share_receipts_points_spent,
    ra.store_count,
    COALESCE(la.own_brand_amount, 0) / NULLIF(la.line_amount, 0) AS own_brand_share,
    COALESCE(la.alcohol_amount, 0) / NULLIF(la.line_amount, 0) AS alcohol_share
FROM mart.dim_client AS c
CROSS JOIN clean.study_period AS sp
INNER JOIN receipt_agg AS ra ON c.client_key = ra.client_key
LEFT JOIN line_agg AS la ON c.client_key = la.client_key;

ALTER TABLE mart.client_features ADD PRIMARY KEY (client_key);
CREATE UNIQUE INDEX client_features_client_id_idx ON mart.client_features (client_id);
