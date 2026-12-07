-- Data audit: every profile figure quoted in docs/data_dictionary.md, one row per metric.
-- Line-level figures come from raw.purchases; receipt-level figures from clean.receipts,
-- which is built from raw.purchases with no rows filtered.

WITH period AS (
    SELECT
        history_start,
        history_end
    FROM clean.study_period
),

client_stats AS (
    SELECT
        COUNT(*) AS n_clients,
        COUNT(DISTINCT c.client_id) AS n_distinct_clients,
        MIN(c.first_issue_date) AS issue_min,
        MAX(c.first_issue_date) AS issue_max,
        MIN(c.first_redeem_date) AS redeem_min,
        MAX(c.first_redeem_date) AS redeem_max,
        COUNT(*) FILTER (WHERE c.first_redeem_date IS NULL) AS redeem_null,
        COUNT(*) FILTER (WHERE c.first_redeem_date > p.history_end) AS redeem_after_history,
        COUNT(*) FILTER (WHERE c.first_redeem_date < c.first_issue_date) AS redeem_before_issue,
        MIN(c.age) AS age_min,
        MAX(c.age) AS age_max,
        COUNT(*) FILTER (WHERE c.age < 14) AS age_below_14,
        COUNT(*) FILTER (WHERE c.age > 100) AS age_above_100,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY c.age) AS age_median,
        COUNT(*) FILTER (WHERE c.gender = 'F') AS gender_f,
        COUNT(*) FILTER (WHERE c.gender = 'M') AS gender_m,
        COUNT(*) FILTER (WHERE c.gender = 'U') AS gender_u
    FROM raw.clients AS c
    CROSS JOIN period AS p
),

product_stats AS (
    SELECT
        COUNT(*) AS n_products,
        COUNT(DISTINCT product_id) AS n_distinct_products,
        COUNT(DISTINCT level_1) AS level_1_distinct,
        COUNT(DISTINCT level_4) AS level_4_distinct,
        COUNT(*) FILTER (WHERE level_1 IS NULL) AS level_1_null,
        COUNT(*) FILTER (WHERE segment_id IS NULL) AS segment_null,
        COUNT(*) FILTER (WHERE brand_id IS NULL) AS brand_null,
        COUNT(*) FILTER (WHERE vendor_id IS NULL) AS vendor_null,
        COUNT(*) FILTER (WHERE netto IS NULL) AS netto_null,
        AVG(is_own_trademark) AS own_trademark_share,
        AVG(is_alcohol) AS alcohol_share
    FROM raw.products
),

line_stats AS (
    SELECT
        COUNT(*) AS n_lines,
        COUNT(*) FILTER (WHERE pr.product_id IS NULL) AS lines_unknown_product,
        MIN(pu.product_quantity) AS quantity_min,
        MAX(pu.product_quantity) AS quantity_max,
        COUNT(*) FILTER (WHERE pu.product_quantity = 0) AS lines_zero_quantity,
        COUNT(*) FILTER (
            WHERE pu.product_quantity = 0 AND pr.netto IS DISTINCT FROM 1
        ) AS zero_quantity_lines_not_netto_1,
        COUNT(*) FILTER (
            WHERE pu.product_quantity = 0 AND pu.trn_sum_from_iss > 0
        ) AS zero_quantity_lines_paid,
        COUNT(*) FILTER (
            WHERE pu.product_quantity <> FLOOR(pu.product_quantity)
        ) AS lines_fractional_quantity,
        COUNT(*) FILTER (WHERE pu.trn_sum_from_iss < 0) AS lines_negative_money,
        COUNT(*) FILTER (WHERE pu.trn_sum_from_red IS NULL) AS lines_points_amount_null,
        MIN(pu.transaction_datetime) AS first_receipt_at,
        MAX(pu.transaction_datetime) AS last_receipt_at
    FROM raw.purchases AS pu
    LEFT JOIN raw.products AS pr ON pu.product_id = pr.product_id
),

-- One scan, three distinct counts: in each grouping set the other two columns are NULL,
-- and none of the three ids is ever NULL in the data, so COUNT(col) = distinct values.
-- (Much faster than COUNT(DISTINCT ...), which sorts all 45.8M rows per column.)
distinct_counts AS (
    SELECT
        COUNT(g.client_id) AS n_clients_with_purchases,
        COUNT(g.store_id) AS n_stores,
        COUNT(g.product_id) AS n_products_bought
    FROM (
        SELECT
            client_id,
            store_id,
            product_id
        FROM raw.purchases
        GROUP BY GROUPING SETS ((client_id), (store_id), (product_id))
    ) AS g
),

-- Two identical lines share client, transaction and product, so they can only sit in a
-- receipt that lists some product more than once; only those receipts are checked.
duplicate_lines AS (
    SELECT COUNT(*) AS n_fully_duplicated_rows
    FROM (
        SELECT 1 AS dup
        FROM raw.purchases AS pu
        INNER JOIN clean.receipts AS r
            ON
                pu.client_id = r.client_id
                AND pu.transaction_id = r.transaction_id
        WHERE r.n_lines > r.n_products
        GROUP BY
            pu.client_id, pu.transaction_id, pu.transaction_datetime,
            pu.regular_points_received, pu.express_points_received,
            pu.regular_points_spent, pu.express_points_spent, pu.purchase_sum,
            pu.store_id, pu.product_id, pu.product_quantity, pu.trn_sum_from_iss,
            pu.trn_sum_from_red
        HAVING COUNT(*) > 1
    ) AS d
),

receipt_lines AS (
    SELECT
        r.receipt_id,
        r.purchase_sum - SUM(l.amount_money + l.amount_points) AS reconciliation_gap,
        BOOL_OR(l.product_quantity = 0) AS has_zero_quantity
    FROM clean.receipts AS r
    INNER JOIN clean.purchase_lines AS l ON r.receipt_id = l.receipt_id
    GROUP BY r.receipt_id, r.purchase_sum
),

receipt_stats AS (
    SELECT
        COUNT(*) AS n_receipts,
        COUNT(DISTINCT transaction_id) AS n_transaction_ids,
        MIN(purchase_sum) AS purchase_sum_min,
        MAX(purchase_sum) AS purchase_sum_max,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY purchase_sum) AS purchase_sum_median,
        AVG((points_spent > 0)::INTEGER) AS share_receipts_points_spent,
        COUNT(*) FILTER (WHERE n_lines > n_products) AS receipts_repeated_product
    FROM clean.receipts
),

shared_ids AS (
    SELECT COUNT(*) AS n_transaction_ids_shared
    FROM (
        SELECT transaction_id
        FROM clean.receipts
        GROUP BY transaction_id
        HAVING COUNT(DISTINCT client_id) > 1
    ) AS s
),

reconciliation AS (
    SELECT
        PERCENTILE_CONT(0.5) WITHIN GROUP (
            ORDER BY ABS(reconciliation_gap)
        ) AS gap_median,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY ABS(reconciliation_gap)) AS gap_p99,
        AVG(has_zero_quantity::INTEGER) AS share_receipts_zero_quantity
    FROM receipt_lines
),

receipts_per_client AS (
    SELECT
        MIN(n) AS n_min,
        PERCENTILE_CONT(0.1) WITHIN GROUP (ORDER BY n) AS n_p10,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY n) AS n_p50,
        PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY n) AS n_p90,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY n) AS n_p99
    FROM (
        SELECT COUNT(*) AS n
        FROM clean.receipts
        GROUP BY client_id
    ) AS rc
),

activity AS (
    SELECT
        MIN(f.recency_days) AS recency_min,
        MAX(f.recency_days) AS recency_max,
        AVG((f.recency_days <= 6)::INTEGER) AS share_recency_6d,
        MAX(f.recency_days) FILTER (WHERE f.in_experiment) AS recency_max_experiment,
        MAX(f.recency_days) FILTER (WHERE NOT f.in_experiment) AS recency_max_other,
        PERCENTILE_DISC(0.5) WITHIN GROUP (
            ORDER BY sp.ref_date::DATE - f.days_since_first_purchase
        ) AS first_purchase_median
    FROM mart.client_features AS f
    CROSS JOIN clean.study_period AS sp
),

experiment_stats AS (
    SELECT
        COUNT(*) AS n_train,
        COUNT(DISTINCT t.client_id) AS n_distinct_train,
        COUNT(*) FILTER (WHERE c.client_id IS NULL) AS train_not_in_clients,
        COUNT(*) FILTER (WHERE ts.client_id IS NOT NULL) AS train_in_test,
        SUM(t.treatment_flg) AS n_treated,
        AVG(t.treatment_flg) AS treated_share,
        AVG(t.target) AS target_rate
    FROM raw.uplift_train AS t
    LEFT JOIN raw.clients AS c ON t.client_id = c.client_id
    LEFT JOIN raw.uplift_test AS ts ON t.client_id = ts.client_id
)

SELECT
    m.table_name,
    m.metric,
    m.value
FROM client_stats AS cs
CROSS JOIN product_stats AS ps
CROSS JOIN line_stats AS ls
CROSS JOIN distinct_counts AS dc
CROSS JOIN duplicate_lines AS dl
CROSS JOIN receipt_stats AS rs
CROSS JOIN shared_ids AS si
CROSS JOIN reconciliation AS rec
CROSS JOIN receipts_per_client AS rpc
CROSS JOIN activity AS act
CROSS JOIN experiment_stats AS es
CROSS JOIN LATERAL (
    VALUES
        ('clients', 'rows', cs.n_clients::TEXT),
        ('clients', 'distinct client_id', cs.n_distinct_clients::TEXT),
        ('clients', 'first_issue_date min', cs.issue_min::TEXT),
        ('clients', 'first_issue_date max', cs.issue_max::TEXT),
        ('clients', 'first_redeem_date min', cs.redeem_min::TEXT),
        ('clients', 'first_redeem_date max', cs.redeem_max::TEXT),
        ('clients', 'first_redeem_date null', cs.redeem_null::TEXT),
        ('clients', 'first_redeem_date after history end', cs.redeem_after_history::TEXT),
        (
            'clients', 'first_redeem_date after history end, %',
            ROUND(100.0 * cs.redeem_after_history / cs.n_clients, 2)::TEXT
        ),
        ('clients', 'first_redeem_date before issue date', cs.redeem_before_issue::TEXT),
        ('clients', 'age min', cs.age_min::TEXT),
        ('clients', 'age max', cs.age_max::TEXT),
        ('clients', 'age < 14', cs.age_below_14::TEXT),
        ('clients', 'age > 100', cs.age_above_100::TEXT),
        (
            'clients', 'age outside 14-100, %',
            ROUND(100.0 * (cs.age_below_14 + cs.age_above_100) / cs.n_clients, 2)::TEXT
        ),
        ('clients', 'age median', cs.age_median::TEXT),
        ('clients', 'gender F', cs.gender_f::TEXT),
        ('clients', 'gender M', cs.gender_m::TEXT),
        ('clients', 'gender U', cs.gender_u::TEXT),
        ('clients', 'gender U, %', ROUND(100.0 * cs.gender_u / cs.n_clients, 1)::TEXT),
        ('products', 'rows', ps.n_products::TEXT),
        ('products', 'distinct product_id', ps.n_distinct_products::TEXT),
        ('products', 'distinct level_1', ps.level_1_distinct::TEXT),
        ('products', 'distinct level_4', ps.level_4_distinct::TEXT),
        ('products', 'level_1 null', ps.level_1_null::TEXT),
        ('products', 'segment_id null', ps.segment_null::TEXT),
        ('products', 'brand_id null', ps.brand_null::TEXT),
        ('products', 'vendor_id null', ps.vendor_null::TEXT),
        ('products', 'netto null', ps.netto_null::TEXT),
        ('products', 'own trademark, %', ROUND(100.0 * ps.own_trademark_share, 1)::TEXT),
        ('products', 'alcohol, %', ROUND(100.0 * ps.alcohol_share, 1)::TEXT),
        ('purchases', 'lines', ls.n_lines::TEXT),
        ('purchases', 'distinct client_id', dc.n_clients_with_purchases::TEXT),
        ('purchases', 'distinct store_id', dc.n_stores::TEXT),
        ('purchases', 'distinct product_id', dc.n_products_bought::TEXT),
        ('purchases', 'lines with product not in products', ls.lines_unknown_product::TEXT),
        ('purchases', 'first receipt', ls.first_receipt_at::TEXT),
        ('purchases', 'last receipt', ls.last_receipt_at::TEXT),
        ('purchases', 'product_quantity min', ls.quantity_min::TEXT),
        ('purchases', 'product_quantity max', ls.quantity_max::TEXT),
        ('purchases', 'lines with quantity 0', ls.lines_zero_quantity::TEXT),
        (
            'purchases', 'quantity-0 lines whose product netto <> 1',
            ls.zero_quantity_lines_not_netto_1::TEXT
        ),
        (
            'purchases', 'quantity-0 lines paid with money, %',
            ROUND(100.0 * ls.zero_quantity_lines_paid / ls.lines_zero_quantity, 1)::TEXT
        ),
        ('purchases', 'lines with fractional quantity', ls.lines_fractional_quantity::TEXT),
        ('purchases', 'lines with negative money amount', ls.lines_negative_money::TEXT),
        ('purchases', 'trn_sum_from_red null', ls.lines_points_amount_null::TEXT),
        (
            'purchases', 'trn_sum_from_red null, %',
            ROUND(100.0 * ls.lines_points_amount_null / ls.n_lines, 1)::TEXT
        ),
        ('purchases', 'fully duplicated row groups', dl.n_fully_duplicated_rows::TEXT),
        ('receipts', 'receipts (client_id, transaction_id)', rs.n_receipts::TEXT),
        ('receipts', 'distinct transaction_id', rs.n_transaction_ids::TEXT),
        ('receipts', 'transaction ids shared by >1 client', si.n_transaction_ids_shared::TEXT),
        ('receipts', 'purchase_sum min', rs.purchase_sum_min::TEXT),
        ('receipts', 'purchase_sum max', rs.purchase_sum_max::TEXT),
        ('receipts', 'purchase_sum median', rs.purchase_sum_median::TEXT),
        (
            'receipts', 'receipts with points spent, %',
            ROUND(100.0 * rs.share_receipts_points_spent, 1)::TEXT
        ),
        (
            'receipts', 'receipts with a quantity-0 line, %',
            ROUND(100.0 * rec.share_receipts_zero_quantity, 1)::TEXT
        ),
        ('receipts', 'receipts listing a product twice', rs.receipts_repeated_product::TEXT),
        (
            'receipts', '|purchase_sum - line amounts| median',
            ROUND(rec.gap_median::NUMERIC, 2)::TEXT
        ),
        ('receipts', '|purchase_sum - line amounts| p99', ROUND(rec.gap_p99::NUMERIC, 2)::TEXT),
        ('receipts', 'receipts per client min', rpc.n_min::TEXT),
        ('receipts', 'receipts per client p10', rpc.n_p10::TEXT),
        ('receipts', 'receipts per client median', rpc.n_p50::TEXT),
        ('receipts', 'receipts per client p90', rpc.n_p90::TEXT),
        ('receipts', 'receipts per client p99', rpc.n_p99::TEXT),
        ('activity', 'recency days min', act.recency_min::TEXT),
        ('activity', 'recency days max', act.recency_max::TEXT),
        ('activity', 'recency days max, experiment clients', act.recency_max_experiment::TEXT),
        ('activity', 'recency days max, other clients', act.recency_max_other::TEXT),
        ('activity', 'recency <= 6 days, %', ROUND(100.0 * act.share_recency_6d, 1)::TEXT),
        ('activity', 'first purchase date, median client', act.first_purchase_median::TEXT),
        ('uplift_train', 'rows', es.n_train::TEXT),
        ('uplift_train', 'distinct client_id', es.n_distinct_train::TEXT),
        ('uplift_train', 'clients not in clients table', es.train_not_in_clients::TEXT),
        ('uplift_train', 'clients also in uplift_test', es.train_in_test::TEXT),
        ('uplift_train', 'treated', es.n_treated::TEXT),
        ('uplift_train', 'treated, %', ROUND(100.0 * es.treated_share, 2)::TEXT),
        ('uplift_train', 'target rate, %', ROUND(100.0 * es.target_rate, 2)::TEXT)
) AS m (table_name, metric, value);
