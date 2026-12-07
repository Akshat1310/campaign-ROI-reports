import numpy as np
import pandas as pd
import pytest

from uplift.benchmark import (
    Draw,
    Scenario,
    activity_score,
    aipw_att,
    attribution_gap,
    band_effect,
    holdout_precision,
    holdout_subsample,
    ipw_att,
    logistic_targeting,
    naive,
    observational_draw,
    percentile_rank,
    propensity_logit,
    psm_att,
    rd_local_linear,
    regression_att,
    run_scenario,
    score,
    targeted_effect,
)


def _world(n=60_000, seed=3):
    """Randomized experiment where both the baseline and the effect rise with activity x,
    so targeting active clients makes the naive comparison overstate the effect."""
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    t = rng.integers(0, 2, n).astype(bool)
    p0 = 0.3 + 0.12 * x
    tau = 0.04 + 0.02 * x
    y = rng.binomial(1, np.clip(p0 + tau * t, 0, 1)).astype(float)
    return x, t, y, tau


def test_percentile_rank_puts_exact_share_at_top():
    r = percentile_rank(np.array([5.0, 1.0, 3.0, 2.0, 4.0, 3.0, 7.0, 0.5, 6.0, 8.0]))
    assert (r >= 70).sum() == 3
    assert r.min() == 0 and r.max() == 90


def test_activity_score_is_standardized():
    rng = np.random.default_rng(0)
    s = activity_score(rng.poisson(10, 5000) + 1, rng.gamma(2, 3000, 5000))
    assert s.mean() == pytest.approx(0, abs=1e-12)
    assert s.std() == pytest.approx(1)


@pytest.mark.parametrize("beta", [0.0, 1.0, 3.0])
def test_logistic_targeting_hits_the_share(beta):
    s = np.random.default_rng(1).normal(size=20_000)
    e = logistic_targeting(s, beta, 0.3)
    assert e.mean() == pytest.approx(0.3, abs=1e-9)
    if beta > 0:
        assert np.corrcoef(s, e)[0, 1] > 0.8


def test_targeted_effect_is_plain_difference_for_a_0_1_rule():
    x, t, y, _ = _world()
    s = x > 0.5
    est = targeted_effect(y, t, s.astype(float)).estimate
    assert est == pytest.approx(y[t & s].mean() - y[~t & s].mean())


def test_targeted_effect_recovers_the_true_att_of_a_probabilistic_rule():
    x, t, y, tau = _world(n=400_000)
    e = logistic_targeting(x, 2.0, 0.3)
    true_att = (e * tau).sum() / e.sum()
    est = targeted_effect(y, t, e)
    assert abs(est.estimate - true_att) < 2.5 * est.se


def test_observational_draw_keeps_targeted_treated_and_untargeted_controls():
    t = np.array([1, 1, 0, 0, 1, 0], bool)
    prob = np.array([1, 0, 1, 0, 1, 0], float)
    d = observational_draw(t, prob, np.random.default_rng(0), bootstrap=False)
    np.testing.assert_array_equal(d.rows, [0, 3, 4, 5])
    np.testing.assert_array_equal(d.treated, [True, False, True, False])


def _obs(x, t, y, e, seed=0):
    d = observational_draw(t, e, np.random.default_rng(seed), bootstrap=False)
    return x[d.rows, None], d.treated, y[d.rows]


def test_adjusted_estimators_recover_att_where_naive_fails():
    x, t, y, tau = _world(n=400_000)
    e = logistic_targeting(x, 1.0, 0.3)
    true_att = (e * tau).sum() / e.sum()
    xx, tt, yy = _obs(x, t, y, e)
    ps = propensity_logit(xx, tt)
    assert naive(yy, tt).estimate - true_att > 0.1  # selection on a strong predictor
    for est in (
        regression_att(yy, tt, xx),
        ipw_att(yy, tt, ps),
        aipw_att(yy, tt, ps, xx),
        psm_att(yy, tt, ps)[0],
    ):
        assert abs(est.estimate - true_att) < 3 * est.se + 0.003, est.method


def test_psm_matches_every_treated_when_overlap_is_good():
    x, t, y, _ = _world()
    xx, tt, yy = _obs(x, t, y, np.full(len(x), 0.3))
    _, share = psm_att(yy, tt, propensity_logit(xx, tt))
    assert share > 0.99


def test_psm_se_on_hand_example():
    # Two treated, three controls on the log-odds line; both treated match control at 0.0.
    y = np.array([1.0, 1.0, 0.0, 1.0, 0.0])
    t = np.array([True, True, False, False, False])
    ps = np.array([0.0, 0.01, 0.0, 1.0, 5.0])
    est, share = psm_att(y, t, ps)
    assert share == 1 and est.estimate == 1.0
    # diffs are both 1 (variance term 0); control at 0.0 used twice, nearest neighbour at 1.0
    # gives sigma2 = 0.5 * (0 - 1)^2 -> var = (2^2 - 2) * 0.5 / 2^2 = 0.25
    assert est.se == pytest.approx(0.5)


def test_rd_recovers_a_known_jump():
    rng = np.random.default_rng(5)
    r = rng.uniform(0, 100, 200_000)
    y = (0.2 + 0.004 * r + 0.05 * (r >= 70) + rng.normal(0, 0.1, len(r))).astype(float)
    for order in (1, 2):
        est = rd_local_linear(y, r, 70, 10, order)
        assert est.estimate == pytest.approx(0.05, abs=3 * est.se)


def test_robust_rd_removes_curvature_bias():
    # Strong curvature: local-linear is biased at a wide bandwidth, local-quadratic is not.
    rng = np.random.default_rng(6)
    r = rng.uniform(0, 100, 400_000)
    y = 0.3 + 0.0004 * (r - 70) ** 2 * (r >= 70) + 0.05 * (r >= 70) + rng.normal(0, 0.05, len(r))
    lin, quad = rd_local_linear(y, r, 70, 20, 1), rd_local_linear(y, r, 70, 20, 2)
    assert abs(lin.estimate - 0.05) > 5 * lin.se
    assert quad.estimate == pytest.approx(0.05, abs=3 * quad.se)
    assert quad.se > lin.se


def test_band_effect_uses_only_clients_near_the_cutoff():
    t = np.array([1, 0, 1, 0], bool)
    y = np.array([1.0, 0.0, 0.0, 1.0])
    r = np.array([69.0, 71.0, 50.0, 90.0])
    assert band_effect(y, t, r, 70, 5).estimate == 1.0


def test_positive_control_is_unbiased_and_covers():
    x, t, y, tau = _world(n=40_000)
    sc = Scenario("random", np.full(len(x), 0.3))
    draws = run_scenario(y, t, x[:, None], sc, n_draws=60, seed=11)
    truth = targeted_effect(y, t, sc.prob).estimate
    s = score(draws, {"random": truth}).set_index("method")
    assert (s["bias"].abs() < 4 * s["bias_mcse"] + 0.002).all()
    assert (s["coverage"] > 0.8).all()


def test_run_scenario_is_reproducible():
    x, t, y, _ = _world(n=5_000)
    sc = Scenario("mild", logistic_targeting(x, 1.0, 0.3))
    a = run_scenario(y, t, x[:, None], sc, n_draws=3, seed=2)
    b = run_scenario(y, t, x[:, None], sc, n_draws=3, seed=2)
    pd.testing.assert_frame_equal(a, b)


def test_score_arithmetic():
    draws = pd.DataFrame(
        {
            "scenario": ["s"] * 4,
            "method": ["m"] * 4,
            "draw": range(4),
            "estimate": [1.0, 2.0, 3.0, 4.0],
            "se": [1.0] * 4,
            "ci_low": [0.0, 1.5, 2.0, 3.5],
            "ci_high": [2.0, 2.5, 4.0, 4.5],
        }
    )
    s = score(draws, {"s": 2.0}).iloc[0]
    assert s["bias"] == pytest.approx(0.5)
    assert s["rmse"] == pytest.approx(np.sqrt((1 + 0 + 1 + 4) / 4))
    assert s["coverage"] == pytest.approx(0.75)  # only [3.5, 4.5] misses 2


def test_holdout_precision_formula():
    h = holdout_precision(0.6, 0.57, 100_000, [0.1], effect=0.03).iloc[0]
    se = np.sqrt(0.6 * 0.4 / 90_000 + 0.57 * 0.43 / 10_000)
    assert h["se"] == pytest.approx(se)
    assert h["forgone_incremental_buyers"] == pytest.approx(300)
    assert 0 < h["power"] < 1


def test_holdout_subsample_matches_formula():
    x, t, y, _ = _world(n=100_000)
    true = y[t].mean() - y[~t].mean()
    sim = holdout_subsample(y, t, 40_000, [0.2], true, n_draws=150, seed=4)
    formula = holdout_precision(y[t].mean(), y[~t].mean(), 40_000, [0.2], true).iloc[0]
    assert sim["ci_half_width"].mean() == pytest.approx(formula["ci_half_width"], rel=0.02)
    assert sim["estimate"].std() == pytest.approx(formula["se"], rel=0.2)


def test_attribution_gap_counts():
    t = np.repeat(np.array([1, 1, 1, 1, 0, 0, 0, 0], bool), 100)
    y = np.repeat(np.array([1, 1, 1, 0, 1, 1, 0, 0], float), 100)
    v = np.full(800, 100.0)
    out = attribution_gap(y, t, v, np.ones(800, bool), n_boot=50).set_index("measure")["value"]
    assert out["attributed buyers"] == 300
    assert out["incremental buyers"] == pytest.approx((0.75 - 0.5) * 400)
    assert out["attributed / incremental (buyers)"] == pytest.approx(3)
    assert out["attributed revenue-equivalent"] == 30_000


def test_draw_dataclass_holds_rows():
    d = Draw(rows=np.array([1, 2]), treated=np.array([True, False]))
    assert len(d.rows) == len(d.treated)


def test_model_matrix_drops_rare_flags_and_standardizes():
    from uplift.benchmark import model_matrix

    cov = pd.DataFrame(
        {"x": np.arange(100.0), "rare": [1.0] + [0.0] * 99, "common": [1.0, 0.0] * 50}
    )
    m = model_matrix(cov)
    assert m.shape == (100, 2)
    np.testing.assert_allclose(m.mean(axis=0), 0, atol=1e-12)


def test_weighting_restores_balance_on_the_selection_variable():
    from uplift.benchmark import balance_diagnostics

    x, t, y, _ = _world(n=100_000)
    e = logistic_targeting(x, 1.0, 0.3)
    d = observational_draw(t, e, np.random.default_rng(0), bootstrap=False)
    table, scores = balance_diagnostics(pd.DataFrame({"x": x}), x[:, None], d)
    row = table.iloc[0]
    assert row["smd_before"] > 0.5
    assert abs(row["smd_weighted"]) < 0.02 and abs(row["smd_matched"]) < 0.02
    assert len(scores) == len(d.rows)


def test_draw_truths_reuse_the_resamples_of_run_scenario():
    from uplift.benchmark import draw_truths

    x, t, y, _ = _world(n=4_000)
    sc = Scenario("top", (x > 0.5).astype(float), percentile_rank(x), 70.0)
    truths = draw_truths(y, t, sc, n_draws=3, seed=9, band_half_width=5)
    draws = run_scenario(y, t, x[:, None], sc, n_draws=3, seed=9)
    # Same resample -> the treated part of the naive estimate and of the truth coincide.
    naive_est = draws[draws["method"] == "naive difference"].set_index("draw")["estimate"]
    assert len(truths) == 3 and "truth_band" in truths
    assert not np.allclose(naive_est.to_numpy(), truths["truth_att"].to_numpy())
    again = draw_truths(y, t, sc, n_draws=3, seed=9, band_half_width=5)
    pd.testing.assert_frame_equal(truths, again)


def test_score_reports_bias_interval_from_paired_errors():
    draws = pd.DataFrame(
        {
            "scenario": ["s"] * 3,
            "method": ["m"] * 3,
            "draw": range(3),
            "estimate": [1.0, 2.0, 3.0],
            "truth_draw": [1.0, 1.0, 1.0],
            "se": [1.0] * 3,
            "ci_low": [0.0] * 3,
            "ci_high": [4.0] * 3,
        }
    )
    s = score(draws, {"s": 1.0}).iloc[0]
    assert s["bias_se"] == pytest.approx(1.0)
    assert s["bias_ci_low"] == pytest.approx(1.0 - 1.959964)


def test_regression_drops_columns_constant_in_the_comparison_group():
    """A standardized dummy that is 0 for every comparison client is a non-zero constant
    there, collinear with the intercept; it must be dropped, not fitted."""
    rng = np.random.default_rng(5)
    n = 20_000
    t = rng.random(n) < 0.3
    x = rng.normal(size=n)
    band = (t & (rng.random(n) < 0.5)).astype(float)  # only targeted clients are in this band
    design = np.column_stack([x, band, 1 - band])
    design = (design - design.mean(axis=0)) / design.std(axis=0)
    y = rng.binomial(1, 0.3 + 0.05 * t + 0.05 * (x > 0)).astype(float)
    e = regression_att(y, t, design)
    assert abs(e.estimate - 0.05) < 0.02
    assert np.isfinite(e.se) and e.se < 0.02
