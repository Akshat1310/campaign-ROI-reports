-- One row per Hillstrom customer, typed and labelled for the replication (docs/decisions.md D28).
-- arm: which e-mail the customer was randomized to; the control arm belongs to both
-- campaign comparisons. zip_code fixes the source's "Surburban" spelling.

-- Views are dropped first (dependent view included) so a change of columns rebuilds cleanly.
DROP VIEW IF EXISTS mart.v_hillstrom_targeting_a;
DROP VIEW IF EXISTS mart.v_hillstrom_customers;

CREATE VIEW mart.v_hillstrom_customers AS
SELECT
    customer_key,
    recency AS recency_months,
    history_segment AS spend_12m_band,
    mens AS bought_mens,
    womens AS bought_womens,
    newbie,
    channel,
    visit,
    conversion,
    history::DOUBLE PRECISION AS spend_12m,
    spend::DOUBLE PRECISION AS spend,
    CASE segment
        WHEN 'Mens E-Mail' THEN 'mens'
        WHEN 'Womens E-Mail' THEN 'womens'
        WHEN 'No E-Mail' THEN 'control'
    END AS arm,
    (segment <> 'No E-Mail')::INTEGER AS emailed,
    CASE zip_code WHEN 'Surburban' THEN 'Suburban' ELSE zip_code END AS zip_area
FROM raw.hillstrom;
