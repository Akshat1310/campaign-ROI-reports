-- Raw row counts must equal the data-row counts recorded in data/SNAPSHOT.md.
-- Returns one row per table; the pipeline fails if any row has ok = false.

WITH expected (table_name, expected_rows) AS (
    VALUES
        ('clients', 400162),
        ('products', 43038),
        ('purchases', 45786568),
        ('uplift_train', 200039),
        ('uplift_test', 200123)
),

actual AS (
    SELECT
        'clients' AS table_name,
        COUNT(*) AS actual_rows
    FROM raw.clients
    UNION ALL
    SELECT
        'products' AS table_name,
        COUNT(*) AS actual_rows
    FROM raw.products
    UNION ALL
    SELECT
        'purchases' AS table_name,
        COUNT(*) AS actual_rows
    FROM raw.purchases
    UNION ALL
    SELECT
        'uplift_train' AS table_name,
        COUNT(*) AS actual_rows
    FROM raw.uplift_train
    UNION ALL
    SELECT
        'uplift_test' AS table_name,
        COUNT(*) AS actual_rows
    FROM raw.uplift_test
)

SELECT
    e.table_name,
    e.expected_rows,
    a.actual_rows,
    a.actual_rows = e.expected_rows AS ok
FROM expected AS e
INNER JOIN actual AS a ON e.table_name = a.table_name
ORDER BY e.table_name;
