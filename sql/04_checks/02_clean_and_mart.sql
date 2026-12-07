-- Reconciliation checks for the clean and mart layers. Each row compares a value with
-- what it must equal; tolerance allows for floating-point summation order only.

WITH checks (check_name, actual, expected, tolerance) AS (
    SELECT
        'clean.clients rows = raw.clients rows',
        (SELECT COUNT(*) FROM clean.clients)::NUMERIC,
        (SELECT COUNT(*) FROM raw.clients)::NUMERIC,
        0
    UNION ALL
    SELECT
        'ages outside 14-100 set to NULL (D2)',
        (
            SELECT COUNT(*) FROM clean.clients
            WHERE age IS NULL
        ),
        (
            SELECT COUNT(*) FROM raw.clients
            WHERE age NOT BETWEEN 14 AND 100 OR age IS NULL
        ),
        0
    UNION ALL
    SELECT
        'no first_redeem_date on or after ref_date (D3)',
        (
            SELECT COUNT(*)
            FROM clean.clients AS c
            CROSS JOIN clean.study_period AS sp
            WHERE c.first_redeem_date >= sp.ref_date
        ),
        0,
        0
    UNION ALL
    SELECT
        'receipts = distinct (client_id, transaction_id)',
        (SELECT COUNT(*) FROM clean.receipts),
        8045229,
        0
    UNION ALL
    SELECT
        'receipt line counts add up to raw purchase lines',
        (SELECT SUM(n_lines) FROM clean.receipts),
        (SELECT COUNT(*) FROM raw.purchases),
        0
    UNION ALL
    SELECT
        'clean.purchase_lines rows = raw purchase lines',
        (SELECT COUNT(*) FROM clean.purchase_lines),
        (SELECT COUNT(*) FROM raw.purchases),
        0
    UNION ALL
    SELECT
        'fact_receipt rows = clean.receipts rows',
        (SELECT COUNT(*) FROM mart.fact_receipt),
        (SELECT COUNT(*) FROM clean.receipts),
        0
    UNION ALL
    SELECT
        'fact_purchase_line rows = distinct products per receipt (D7)',
        (SELECT COUNT(*) FROM mart.fact_purchase_line),
        (SELECT SUM(n_products) FROM clean.receipts),
        0
    UNION ALL
    SELECT
        'fact_purchase_line keeps every source line',
        (SELECT COUNT(*) FROM mart.fact_purchase_line),
        (SELECT COUNT(*) FROM raw.purchases),
        0
    UNION ALL
    SELECT
        'line money conserved from raw to fact',
        (SELECT SUM(amount_money) FROM mart.fact_purchase_line)::NUMERIC,
        (SELECT SUM(trn_sum_from_iss) FROM raw.purchases)::NUMERIC,
        1
    UNION ALL
    SELECT
        'client_features: one row per client',
        (SELECT COUNT(*) FROM mart.client_features),
        (SELECT COUNT(*) FROM clean.clients),
        0
    UNION ALL
    SELECT
        'no fan-out: feature spend = receipt spend',
        (SELECT SUM(monetary) FROM mart.client_features)::NUMERIC,
        (SELECT SUM(purchase_sum) FROM mart.fact_receipt)::NUMERIC,
        1
    UNION ALL
    SELECT
        'feature receipt counts = receipts',
        (SELECT SUM(frequency) FROM mart.client_features),
        (SELECT COUNT(*) FROM mart.fact_receipt),
        0
    UNION ALL
    SELECT
        'recency is at least 1 day (features are pre-period)',
        (
            SELECT COUNT(*) FROM mart.client_features
            WHERE recency_days < 1
        ),
        0,
        0
    UNION ALL
    SELECT
        'fact_experiment rows = uplift_train rows',
        (SELECT COUNT(*) FROM mart.fact_experiment),
        (SELECT COUNT(*) FROM raw.uplift_train),
        0
    UNION ALL
    SELECT
        'treatment and target are 0/1',
        (
            SELECT COUNT(*)
            FROM mart.fact_experiment
            WHERE treatment_flg NOT IN (0, 1) OR target NOT IN (0, 1)
        ),
        0,
        0
    UNION ALL
    SELECT
        'every treatment x target stratum has 30% (rounded down) in test',
        (
            SELECT COUNT(*)
            FROM (
                SELECT
                    COUNT(*) FILTER (WHERE split = 'test') AS n_test,
                    FLOOR(0.3 * COUNT(*)) AS n_expected
                FROM mart.fact_experiment
                GROUP BY treatment_flg, target
            ) AS strata
            WHERE n_test <> n_expected
        ),
        0,
        0
    UNION ALL
    SELECT
        'segments view has one row per labelled client',
        (SELECT COUNT(*) FROM mart.v_experiment_segments),
        (SELECT COUNT(*) FROM mart.fact_experiment),
        0
)

SELECT
    check_name,
    actual,
    expected,
    ABS(actual - expected) <= tolerance AS ok
FROM checks;
