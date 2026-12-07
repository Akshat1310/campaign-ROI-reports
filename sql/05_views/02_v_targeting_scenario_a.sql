-- Scenario A of the benchmark (docs/decisions.md D18, D21): each labelled client's position
-- in the 90-day spend ranking and whether the "top 30% by 90-day spend" rule targets them.
-- Ties in spend are broken by client_key, the order the Python benchmark reads clients in.

CREATE OR REPLACE VIEW mart.v_targeting_scenario_a AS
WITH ranked AS (
    SELECT
        client_key,
        treatment_flg,
        target,
        monetary_90d,
        avg_receipt_value,
        ROW_NUMBER() OVER (ORDER BY monetary_90d, client_key) - 1 AS spend_rank,
        COUNT(*) OVER () AS n_clients,
        NTILE(10) OVER (ORDER BY monetary_90d DESC, client_key DESC) AS spend_decile
    FROM mart.v_experiment_clients
)

SELECT
    client_key,
    treatment_flg,
    target,
    monetary_90d,
    avg_receipt_value,
    spend_decile,
    100.0 * spend_rank / n_clients AS spend_percentile,
    100.0 * spend_rank / n_clients >= 70 AS targeted_a
FROM ranked;
