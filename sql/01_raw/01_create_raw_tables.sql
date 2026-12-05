-- Raw layer: exact copies of the X5 RetailHero CSV files, typed as they arrive.
-- No cleaning here; that happens in sql/02_clean.

CREATE SCHEMA IF NOT EXISTS raw;

DROP TABLE IF EXISTS raw.clients;
CREATE TABLE raw.clients (
    client_id TEXT,
    first_issue_date TIMESTAMP,
    first_redeem_date TIMESTAMP,
    age INTEGER,
    gender TEXT
);

DROP TABLE IF EXISTS raw.products;
CREATE TABLE raw.products (
    product_id TEXT,
    level_1 TEXT,
    level_2 TEXT,
    level_3 TEXT,
    level_4 TEXT,
    segment_id DOUBLE PRECISION,
    brand_id TEXT,
    vendor_id TEXT,
    netto DOUBLE PRECISION,
    is_own_trademark SMALLINT,
    is_alcohol SMALLINT
);

-- One row per receipt line. purchase_sum and the points columns are receipt-level
-- values repeated on every line of the receipt.
DROP TABLE IF EXISTS raw.purchases;
CREATE TABLE raw.purchases (
    client_id TEXT,
    transaction_id TEXT,
    transaction_datetime TIMESTAMP,
    regular_points_received DOUBLE PRECISION,
    express_points_received DOUBLE PRECISION,
    regular_points_spent DOUBLE PRECISION,
    express_points_spent DOUBLE PRECISION,
    purchase_sum DOUBLE PRECISION,
    store_id TEXT,
    product_id TEXT,
    product_quantity DOUBLE PRECISION,
    trn_sum_from_iss DOUBLE PRECISION,
    trn_sum_from_red DOUBLE PRECISION
);

DROP TABLE IF EXISTS raw.uplift_train;
CREATE TABLE raw.uplift_train (
    client_id TEXT,
    treatment_flg SMALLINT,
    target SMALLINT
);

-- Unlabelled; kept only for completeness. Never used for any estimate.
DROP TABLE IF EXISTS raw.uplift_test;
CREATE TABLE raw.uplift_test (
    client_id TEXT
);
