import numpy as np
import pandas as pd
import pytest
from statsmodels.stats.multitest import multipletests

from uplift import models
from uplift.profit import (
    DEPTHS,
    bootstrap,
    break_even_uplift,
    decile_table,
    gain_by_depth,
    optimum,
    profit,
    qini,
    recommended_depth,
    sensitivity_grid,
)
from uplift.segments import heterogeneity_tests, holm, segment_effects


def test_holm_matches_statsmodels():
    p = np.array([0.01, 0.04, 0.03, 0.005, 0.5, 0.02])
    expected = multipletests(p, method="holm")[1]
    np.testing.assert_allclose(holm(p), expected)


def _segment_world(n=200_000, seed=1):
    rng = np.random.default_rng(seed)
    t = rng.integers(0, 2, n)
    a = rng.choice(["a1", "a2", "a3"], n)
    b = rng.choice(["b1", "b2"], n)
    effect = np.select([a == "a1", a == "a2"], [0.08, 0.0], -0.05)
    y = (rng.random(n) < 0.5 + effect * t).astype(int)
    return pd.DataFrame({"treatment_flg": t, "target": y, "fam_a": a, "fam_b": b})


def test_segment_effects_and_heterogeneity():
    df = _segment_world()
    seg = segment_effects(df, ["fam_a", "fam_b"])
    a = seg.set_index("level")
    assert a.loc["a1", "effect"] == pytest.approx(0.08, abs=0.01)
    assert a.loc["a3", "effect"] == pytest.approx(-0.05, abs=0.01)
    assert bool(a.loc["a3", "put_off"]) and not bool(a.loc["a2", "put_off"])
    het = heterogeneity_tests(seg).set_index("family")
    assert het.loc["fam_a", "heterogeneous"]
    assert not het.loc["fam_b", "heterogeneous"]  # b carries no effect differences
    assert het.loc["fam_a", "df"] == 2


def test_heterogeneity_statistic_by_hand():
    eff = pd.DataFrame({"family": ["f", "f"], "effect": [0.1, 0.0], "se": [0.05, 0.05]})
    # pooled = 0.05, Q = 2 * (0.05 / 0.05)^2 = 2
    assert heterogeneity_tests(eff)["chi2"].iloc[0] == pytest.approx(2.0)


def test_gain_by_depth_by_hand():
    # Ranked: client 0 (SMS, bought, v=100), 1 (control, no), 2 (SMS, no), 3 (control, bought, v=50)
    y = np.array([1, 0, 0, 1])
    t = np.array([1, 0, 1, 0])
    v = np.array([100.0, 80.0, 60.0, 50.0])
    score = np.array([4, 3, 2, 1])
    g = gain_by_depth(y, t, v, score, depths=np.array([0.0, 0.5, 1.0]), list_size=1000)
    # depth 0.5: SMS rate 1/1, control 0/1 -> effect 1; revenue effect 100 - 0
    # depth 1.0: SMS 1/2, control 1/2 -> effect 0; revenue effect 50 - 25 = 25
    np.testing.assert_allclose(g["effect"], [0.0, 1.0, 0.0])
    np.testing.assert_allclose(g["incremental_buyers"], [0.0, 500.0, 0.0])
    np.testing.assert_allclose(g["incremental_revenue"], [0.0, 50_000.0, 25_000.0])
    np.testing.assert_allclose(profit(g, margin=0.2, cost=3.0), [0.0, 8_500.0, 2_000.0])
    opt = optimum(g, margin=0.2, cost=3.0)
    assert (opt.depth, opt.profit) == (0.5, 8_500.0)


def test_break_even_and_grid():
    assert break_even_uplift(500.0, margin=0.25, cost=2.5) == pytest.approx(0.02)
    g = pd.DataFrame(
        {
            "depth": [0.0, 0.5, 1.0],
            "targeted": [0, 50, 100],
            "incremental_revenue": [0.0, 1000.0, 1200.0],
        }
    )
    grid = sensitivity_grid(g, margins=(0.2,), costs=(1.0, 3.0, 10.0), mean_value=500.0)
    # cost 1: profits 0, 150, 140 -> 0.5; cost 3: 0, 50, -60 -> 0.5; cost 10: 0, -300, -760 -> 0
    assert grid["optimal_depth"].tolist() == [0.5, 0.5, 0.0]
    assert grid["max_profit"].tolist() == pytest.approx([150.0, 50.0, 0.0])


def test_recommended_depth_prefers_shallowest_equivalent():
    g = pd.DataFrame(
        {
            "depth": [0.0, 0.1, 0.2],
            "targeted": [0, 10, 20],
            "incremental_revenue": [0.0, 100.0, 110.0],
        }
    )
    rng = np.random.default_rng(0)
    base = profit(g, 1.0, 0.0)
    # depth 0.1 and 0.2 are indistinguishable; depth 0 is clearly worse
    boot = base + rng.normal(0, [0.0, 20.0, 20.0], size=(500, 3))
    assert recommended_depth(g, boot, 1.0, 0.0) == 0.1


def _uplift_world(n=8000, seed=5):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 4))
    t = rng.integers(0, 2, n)
    effect = np.where(x[:, 0] > 0, 0.25, 0.0)
    y = (rng.random(n) < 0.4 + 0.1 * x[:, 1].clip(-2, 2) + effect * t).astype(int)
    return x, y, t, effect


@pytest.mark.parametrize("fit", [models.t_learner, models.class_transformation])
def test_meta_learners_rank_responders_first(fit):
    x, y, t, effect = _uplift_world()
    score, _ = fit(x, y, t, x)
    assert score[effect > 0].mean() - score[effect == 0].mean() > 0.1


def test_causal_forest_ranks_responders_first(monkeypatch):
    monkeypatch.setattr(models, "FOREST_TREES", 200)
    monkeypatch.setattr(models, "FOREST_GRID", {"min_samples_leaf": [20], "max_features": [1.0]})
    x, y, t, effect = _uplift_world()
    score, params = models.causal_forest(x, y, t, x)
    assert score[effect > 0].mean() - score[effect == 0].mean() > 0.1
    assert params["min_samples_leaf"] == 20


def test_evaluation_is_reproducible_and_rewards_a_good_score():
    x, y, t, effect = _uplift_world(n=20_000)
    v = np.full(len(y), 100.0)
    good, noise = effect + 0.01 * x[:, 2], np.random.default_rng(9).random(len(y))
    assert qini(y, t, good) > qini(y, t, noise) + 0.05
    b1 = bootstrap(y, t, v, {"good": good, "noise": noise}, n_boot=20)
    b2 = bootstrap(y, t, v, {"good": good, "noise": noise}, n_boot=20)
    pd.testing.assert_frame_equal(b1.qini, b2.qini)
    assert b1.profit["good"].shape == (20, len(DEPTHS))
    dec = decile_table(y, t, v, good)
    assert dec["effect"].iloc[:5].mean() > dec["effect"].iloc[5:].mean() + 0.15
    assert dec[["n_sms", "n_control"]].to_numpy().sum() == len(y)


def test_cuped_is_unbiased_and_less_noisy():
    rng = np.random.default_rng(11)
    full, adjusted = [], []
    for _ in range(300):
        n = 4000
        t = rng.integers(0, 2, n)
        v = rng.lognormal(6, 0.6, n)
        y = (rng.random(n) < 0.6 + 0.05 * t).astype(int)
        score = np.zeros(n)
        full.append(gain_by_depth(y, t, v, score, np.array([1.0]), n)["incremental_revenue"][0])
        adjusted.append(
            gain_by_depth(y, t, v, score, np.array([1.0]), n, adjust=True)["incremental_revenue"][0]
        )
    truth = 0.05 * np.exp(6 + 0.6**2 / 2) * 4000
    assert np.mean(adjusted) == pytest.approx(truth, rel=0.05)
    assert np.std(adjusted) < 0.9 * np.std(full)


def test_cross_fit_scores_every_row_out_of_fold(monkeypatch):
    monkeypatch.setattr(models, "FOREST_TREES", 100)
    monkeypatch.setattr(models, "FOREST_GRID", {"min_samples_leaf": [20], "max_features": [1.0]})
    monkeypatch.setattr(
        models, "GRID", {"learning_rate": [0.1], "max_leaf_nodes": [15], "min_samples_leaf": [200]}
    )
    x, y, t, effect = _uplift_world(n=5000)
    scores = models.cross_fit(x, y, t, n_folds=3)
    for s in scores.values():
        assert np.isfinite(s).all()
    assert scores["t_learner"][effect > 0].mean() - scores["t_learner"][effect == 0].mean() > 0.1
