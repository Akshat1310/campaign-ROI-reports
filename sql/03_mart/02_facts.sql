-- Fact tables. fact_receipt holds receipt-level money and points (one row per receipt);
-- fact_purchase_line holds line-level amounts (one row per receipt x product, enforced by
-- its primary key). Keeping them apart stops receipt totals being summed over lines
-- (docs/decisions.md D4, D7).

DROP TABLE IF EXISTS mart.fact_receipt;
CREATE TABLE mart.fact_receipt AS
SELECT
    r.receipt_id AS receipt_key,
    c.client_key,
    s.store_key,
    TO_CHAR(r.transaction_datetime, 'YYYYMMDD')::INTEGER AS date_key,
    r.transaction_id,
    r.transaction_datetime,
    r.purchase_sum,
    r.points_received,
    r.points_spent,
    r.n_lines,
    r.n_products
FROM clean.receipts AS r
INNER JOIN mart.dim_client AS c ON r.client_id = c.client_id
INNER JOIN mart.dim_store AS s ON r.store_id = s.store_id;

ALTER TABLE mart.fact_receipt ADD PRIMARY KEY (receipt_key);
CREATE INDEX fact_receipt_client_time_idx
ON mart.fact_receipt (client_key, transaction_datetime);
CREATE INDEX fact_receipt_date_idx ON mart.fact_receipt (date_key);

DROP TABLE IF EXISTS mart.fact_purchase_line;
CREATE TABLE mart.fact_purchase_line AS
SELECT
    l.receipt_id AS receipt_key,
    p.product_key,
    r.client_key,
    r.store_key,
    r.date_key,
    l.product_quantity,
    l.amount_money,
    l.amount_points
FROM clean.purchase_lines AS l
INNER JOIN mart.fact_receipt AS r ON l.receipt_id = r.receipt_key
INNER JOIN mart.dim_product AS p ON l.product_id = p.product_id;

ALTER TABLE mart.fact_purchase_line ADD PRIMARY KEY (receipt_key, product_key);
CREATE INDEX fact_purchase_line_client_idx ON mart.fact_purchase_line (client_key);
CREATE INDEX fact_purchase_line_product_idx ON mart.fact_purchase_line (product_key);

-- split (D38): inside each treatment x target stratum, the first 30% by a salted hash
-- of client_id go to test, so the split is exactly stratified and reproducible.
DROP TABLE IF EXISTS mart.fact_experiment;
CREATE TABLE mart.fact_experiment AS
WITH ordered AS (
    SELECT
        c.client_key,
        e.client_id,
        e.treatment_flg,
        e.target,
        ROW_NUMBER() OVER (
            PARTITION BY e.treatment_flg, e.target
            ORDER BY MD5('20191201' || e.client_id)
        ) AS stratum_pos,
        COUNT(*) OVER (PARTITION BY e.treatment_flg, e.target) AS stratum_size
    FROM clean.experiment AS e
    INNER JOIN mart.dim_client AS c ON e.client_id = c.client_id
)

SELECT
    client_key,
    client_id,
    treatment_flg,
    target,
    CASE WHEN stratum_pos <= FLOOR(0.3 * stratum_size) THEN 'test' ELSE 'train' END AS split
FROM ordered;

ALTER TABLE mart.fact_experiment ADD PRIMARY KEY (client_key);
