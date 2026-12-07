-- Hillstrom raw table against data/SNAPSHOT.md and the published design: 64,000 rows,
-- three arms of the recorded sizes, no missing values, purchases only by visitors and
-- spend only with a purchase.

WITH expected (check_name, expected_value) AS (
    VALUES
        ('rows', 64000),
        ('arm mens', 21307),
        ('arm womens', 21387),
        ('arm control', 21306),
        ('rows with a missing value', 0),
        ('conversions without a visit', 0),
        ('spend without a conversion or conversion without spend', 0)
),

actual AS (
    SELECT
        'rows' AS check_name,
        COUNT(*) AS actual_value
    FROM mart.v_hillstrom_customers
    UNION ALL
    SELECT
        'arm ' || arm AS check_name,
        COUNT(*) AS actual_value
    FROM mart.v_hillstrom_customers
    GROUP BY arm
    UNION ALL
    SELECT
        'rows with a missing value' AS check_name,
        COUNT(*) AS actual_value
    FROM mart.v_hillstrom_customers AS h
    WHERE NOT (h IS NOT NULL)
    UNION ALL
    SELECT
        'conversions without a visit' AS check_name,
        COUNT(*) FILTER (WHERE conversion = 1 AND visit = 0) AS actual_value
    FROM mart.v_hillstrom_customers
    UNION ALL
    SELECT
        'spend without a conversion or conversion without spend' AS check_name,
        COUNT(*) FILTER (WHERE (spend > 0) <> (conversion = 1)) AS actual_value
    FROM mart.v_hillstrom_customers
)

SELECT
    e.check_name,
    e.expected_value,
    a.actual_value,
    a.actual_value = e.expected_value AS ok
FROM expected AS e
LEFT JOIN actual AS a ON e.check_name = a.check_name
ORDER BY e.check_name;
