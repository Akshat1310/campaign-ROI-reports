-- Ranking dimension: one row per score a marketing team could rank the list by (D39, D43).

CREATE OR REPLACE VIEW report.v_pbi_rankings AS
SELECT
    r.score,
    r.ranking,
    r.sort_order,
    r.ranking_type,
    r.note
FROM (
    VALUES
        (
            'causal_forest', 'Causal forest', 1, 'uplift model',
            'Only ranking whose profit beats sending to everyone (D43)'
        ),
        (
            't_learner', 'T-learner', 2, 'uplift model',
            'Chosen by the pre-registered D40 rule'
        ),
        ('class_transformation', 'Class transformation', 3, 'uplift model', 'Second uplift model'),
        (
            'purchase_probability', 'Purchase probability', 4, 'marketing baseline',
            'Most likely to buy; ignores the SMS effect'
        ),
        (
            'spend_90d', '90-day spend', 5, 'marketing baseline',
            'Best customers: the Scenario A rule'
        ),
        ('random', 'Random', 6, 'control', 'No information: the positive control')
) AS r (score, ranking, sort_order, ranking_type, note);
