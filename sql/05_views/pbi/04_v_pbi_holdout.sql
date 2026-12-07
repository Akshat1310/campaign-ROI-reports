-- Holdout sizing (Q5; D26, D34): precision bought by each holdout share and what it costs.

CREATE OR REPLACE VIEW report.v_pbi_holdout AS
SELECT
    dataset,
    campaign,
    list,
    holdout_share,
    n_holdout,
    power,
    forgone_incremental_buyers,
    100 * ci_half_width AS ci_half_width_pp,
    100 * mde_80 AS mde_80_pp
FROM report.holdout;
