-- Qini coefficient of every ranking: pre-registered test split (D40) and cross-fitted (D43).

CREATE OR REPLACE VIEW report.v_pbi_qini AS
SELECT
    score,
    evaluation,
    qini,
    ci_low,
    ci_high
FROM report.qini;
