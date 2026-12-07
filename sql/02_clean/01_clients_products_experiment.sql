-- Clean layer, small tables: study period, clients, products and the experiment.
-- Rules are documented in docs/decisions.md (D1-D3, D6, D8).

CREATE SCHEMA IF NOT EXISTS clean;

DROP TABLE IF EXISTS clean.study_period;
CREATE TABLE clean.study_period AS
SELECT
    MIN(transaction_datetime) AS history_start,
    MAX(transaction_datetime) AS history_end,
    -- start of the day after the last receipt: the as-of date for every feature
    DATE_TRUNC('day', MAX(transaction_datetime)) + INTERVAL '1 day' AS ref_date
FROM raw.purchases;

DROP TABLE IF EXISTS clean.clients;
CREATE TABLE clean.clients AS
SELECT
    c.client_id,
    c.first_issue_date,
    c.gender,
    CASE WHEN c.first_redeem_date < sp.ref_date THEN c.first_redeem_date END AS first_redeem_date,
    COALESCE(c.first_redeem_date < sp.ref_date, FALSE) AS redeemed_by_ref_date,
    CASE WHEN c.age BETWEEN 14 AND 100 THEN c.age END AS age
FROM raw.clients AS c
CROSS JOIN clean.study_period AS sp;

ALTER TABLE clean.clients ADD PRIMARY KEY (client_id);

DROP TABLE IF EXISTS clean.products;
CREATE TABLE clean.products AS
SELECT
    product_id,
    level_1,
    level_2,
    level_3,
    level_4,
    segment_id::INTEGER AS segment_id,
    brand_id,
    vendor_id,
    netto,
    is_own_trademark = 1 AS is_own_trademark,
    is_alcohol = 1 AS is_alcohol
FROM raw.products;

ALTER TABLE clean.products ADD PRIMARY KEY (product_id);

DROP TABLE IF EXISTS clean.experiment;
CREATE TABLE clean.experiment AS
SELECT
    client_id,
    treatment_flg,
    target
FROM raw.uplift_train;

ALTER TABLE clean.experiment ADD PRIMARY KEY (client_id);
