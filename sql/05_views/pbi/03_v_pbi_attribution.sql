-- What a "conversions after send" report credits to the campaign vs what it caused
-- (D24, D33), with bootstrap 95% intervals.

CREATE OR REPLACE VIEW report.v_pbi_attribution AS
SELECT
    dataset,
    campaign,
    list,
    measure,
    value,
    ci_low,
    ci_high,
    n_sent,
    CASE
        WHEN measure LIKE 'attributed / incremental%' THEN 'inflation factor'
        WHEN measure LIKE 'attributed%' THEN 'attributed'
        ELSE 'incremental'
    END AS measure_type
FROM report.attribution;
