-- Star-schema dimensions. Surrogate integer keys keep the 45M-row fact table small and
-- its joins fast; the original text ids stay on each dimension for lookups.

CREATE SCHEMA IF NOT EXISTS mart;

DROP TABLE IF EXISTS mart.dim_date;
CREATE TABLE mart.dim_date AS
SELECT
    TO_CHAR(g.d, 'YYYYMMDD')::INTEGER AS date_key,
    g.d::DATE AS calendar_date,
    EXTRACT(ISODOW FROM g.d)::INTEGER AS iso_day_of_week,
    TO_CHAR(g.d, 'Dy') AS day_name,
    EXTRACT(ISODOW FROM g.d) IN (6, 7) AS is_weekend,
    DATE_TRUNC('week', g.d)::DATE AS week_start,
    DATE_TRUNC('month', g.d)::DATE AS month_start,
    -- days before the reference date, so 1 = the last day of history
    sp.ref_date::DATE - g.d::DATE AS days_before_ref
FROM clean.study_period AS sp
CROSS JOIN
    GENERATE_SERIES(
        DATE_TRUNC('day', sp.history_start),
        sp.ref_date - INTERVAL '1 day',
        INTERVAL '1 day'
    ) AS g (d);

ALTER TABLE mart.dim_date ADD PRIMARY KEY (date_key);

DROP TABLE IF EXISTS mart.dim_client;
CREATE TABLE mart.dim_client AS
SELECT
    ROW_NUMBER() OVER (ORDER BY c.client_id)::INTEGER AS client_key,
    c.client_id,
    c.gender,
    c.age,
    CASE
        WHEN c.age IS NULL THEN 'unknown'
        WHEN c.age < 25 THEN '14-24'
        WHEN c.age < 35 THEN '25-34'
        WHEN c.age < 45 THEN '35-44'
        WHEN c.age < 55 THEN '45-54'
        WHEN c.age < 65 THEN '55-64'
        ELSE '65+'
    END AS age_band,
    c.first_issue_date,
    c.first_redeem_date,
    c.redeemed_by_ref_date,
    e.client_id IS NOT NULL AS in_experiment
FROM clean.clients AS c
LEFT JOIN clean.experiment AS e ON c.client_id = e.client_id;

ALTER TABLE mart.dim_client ADD PRIMARY KEY (client_key);
CREATE UNIQUE INDEX dim_client_client_id_idx ON mart.dim_client (client_id);

DROP TABLE IF EXISTS mart.dim_product;
CREATE TABLE mart.dim_product AS
SELECT
    ROW_NUMBER() OVER (ORDER BY product_id)::INTEGER AS product_key,
    product_id,
    level_1,
    level_2,
    level_3,
    level_4,
    segment_id,
    brand_id,
    vendor_id,
    netto,
    is_own_trademark,
    is_alcohol
FROM clean.products;

ALTER TABLE mart.dim_product ADD PRIMARY KEY (product_key);
CREATE UNIQUE INDEX dim_product_product_id_idx ON mart.dim_product (product_id);

DROP TABLE IF EXISTS mart.dim_store;
CREATE TABLE mart.dim_store AS
SELECT
    ROW_NUMBER() OVER (ORDER BY store_id)::INTEGER AS store_key,
    store_id,
    COUNT(*) AS n_receipts,
    COUNT(DISTINCT client_id) AS n_clients,
    MIN(transaction_datetime) AS first_receipt_at,
    MAX(transaction_datetime) AS last_receipt_at
FROM clean.receipts
GROUP BY store_id;

ALTER TABLE mart.dim_store ADD PRIMARY KEY (store_key);
CREATE UNIQUE INDEX dim_store_store_id_idx ON mart.dim_store (store_id);
