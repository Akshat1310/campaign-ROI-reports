-- Observed SMS effect by score decile, cross-fitted scores, all clients (D40, D43).

CREATE OR REPLACE VIEW report.v_pbi_deciles AS
SELECT
    score,
    decile,
    mean_receipt_value,
    n_sms + n_control AS clients,
    100 * effect AS effect_pp,
    100 * ci_low AS ci_low_pp,
    100 * ci_high AS ci_high_pp
FROM report.deciles;
