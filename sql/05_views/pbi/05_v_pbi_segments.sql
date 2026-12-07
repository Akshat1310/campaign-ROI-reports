-- Pre-registered segment effects with Holm-adjusted p-values (D37), and whether the effect
-- differs across each family's levels.

CREATE OR REPLACE VIEW report.v_pbi_segments AS
SELECT
    s.family,
    s.level,
    s.p_holm,
    s.put_off,
    h.heterogeneous AS family_heterogeneous,
    h.p_holm AS family_p_holm,
    s.n_sms + s.n_control AS clients,
    100 * s.rate_sms AS rate_sms_pct,
    100 * s.rate_control AS rate_control_pct,
    100 * s.effect AS effect_pp,
    100 * s.ci_low AS ci_low_pp,
    100 * s.ci_high AS ci_high_pp
FROM report.segments AS s
INNER JOIN report.heterogeneity AS h ON s.family = h.family;
