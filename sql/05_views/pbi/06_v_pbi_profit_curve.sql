-- Profit-curve inputs by ranking and depth (D43, D44). Profit itself is computed in DAX from
-- these columns with the margin and SMS-cost parameters, exactly as in the Excel model:
--   profit = margin * revenue_effect * depth * list_size - cost * depth * list_size
--   interval = margin * rev_low (or rev_high) * list_size - cost * depth * list_size

CREATE OR REPLACE VIEW report.v_pbi_profit_curve AS
SELECT
    c.score,
    c.depth_pct,
    c.depth,
    c.effect,
    c.revenue_effect,
    c.rev_low,
    c.rev_high,
    c.rev_vs_all_low,
    c.rev_vs_all_high,
    c.rev_vs_spend_low,
    c.rev_vs_spend_high
FROM report.profit_curves AS c;
