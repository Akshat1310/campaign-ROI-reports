-- Receipt lines with the receipt key attached. Only line-level columns are kept here;
-- receipt-level values live in clean.receipts (docs/decisions.md D4-D6).

DROP TABLE IF EXISTS clean.purchase_lines;
CREATE TABLE clean.purchase_lines AS
SELECT
    r.receipt_id,
    p.client_id,
    p.product_id,
    p.product_quantity,
    p.trn_sum_from_iss AS amount_money,
    -- NULL means nothing on the line was paid with points
    COALESCE(p.trn_sum_from_red, 0) AS amount_points
FROM raw.purchases AS p
INNER JOIN clean.receipts AS r
    ON
        p.client_id = r.client_id
        AND p.transaction_id = r.transaction_id;
