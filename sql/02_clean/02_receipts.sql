-- One row per receipt, keyed by (client_id, transaction_id) because 28 transaction ids
-- are shared by two clients. Receipt-level columns repeat on every line, so they are
-- taken once with MIN(), never summed (docs/decisions.md D4, D6).

DROP TABLE IF EXISTS clean.receipts;
CREATE TABLE clean.receipts AS
SELECT
    ROW_NUMBER() OVER (ORDER BY client_id, transaction_id) AS receipt_id,
    client_id,
    transaction_id,
    MIN(transaction_datetime) AS transaction_datetime,
    MIN(store_id) AS store_id,
    MIN(purchase_sum) AS purchase_sum,
    MIN(regular_points_received + express_points_received) AS points_received,
    -- spent points are stored as negatives; 0 - x avoids a floating-point "-0"
    0 - MIN(regular_points_spent + express_points_spent) AS points_spent,
    COUNT(*) AS n_lines,
    COUNT(DISTINCT product_id) AS n_products
FROM raw.purchases
GROUP BY client_id, transaction_id;

ALTER TABLE clean.receipts ADD PRIMARY KEY (receipt_id);
CREATE UNIQUE INDEX receipts_client_trn_idx ON clean.receipts (client_id, transaction_id);
