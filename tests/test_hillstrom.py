import numpy as np
import pandas as pd
import pytest

from uplift import hillstrom as h
from uplift.benchmark_run import run_study
from uplift.hillstrom_run import campaign_seed


def _file(n=6_000, seed=0):
    """A synthetic customer file with the columns of mart.v_hillstrom_customers."""
    rng = np.random.default_rng(seed)
    spend_12m = np.round(np.maximum(29.99, rng.gamma(1.2, 200, n)), 2)
    bands = pd.cut(spend_12m, [0, 100, 200, 350, 500, 750, 1000, np.inf], labels=list("1234567"))
    mens = rng.integers(0, 2, n)
    return pd.DataFrame(
        {
            "customer_key": np.arange(1, n + 1),
            "arm": rng.choice(["mens", "womens", "control"], n),
            "recency_months": rng.integers(1, 13, n),
            "spend_12m": spend_12m,
            "spend_12m_band": bands.astype(str),
            "bought_mens": mens,
            "bought_womens": np.where(mens == 0, 1, rng.integers(0, 2, n)),
            "newbie": rng.integers(0, 2, n),
            "zip_area": rng.choice(["Rural", "Suburban", "Urban"], n),
            "channel": rng.choice(["Multichannel", "Phone", "Web"], n),
            "visit": rng.integers(0, 2, n),
            "conversion": 0,
            "spend": 0.0,
        }
    )


def test_spend_rank_keeps_ties_together():
    r = h.spend_rank(np.array([10.0, 20.0, 20.0, 30.0, 40.0]))
    assert list(r) == [0, 20, 20, 60, 80]


def test_cutoff_never_splits_tied_customers():
    x = np.array([1.0, 2, 3, 4, 5, 6, 7, 7, 9, 10])
    rank = h.spend_rank(x)
    targeted = rank >= h.top_share_cutoff(rank, 70)
    # The ordinal top 30% is {7, 9, 10}; the other customer who spent 7 joins them.
    assert targeted.sum() == 4
    assert set(x[targeted]) == {7.0, 9.0, 10.0}


def test_top_share_without_ties_is_exact():
    rank = h.spend_rank(np.arange(1000.0))
    assert (rank >= h.top_share_cutoff(rank, 70)).sum() == 300


def test_rfm_score_rewards_spend_and_recency():
    s = h.rfm_score(np.array([1, 12, 1, 12]), np.array([500.0, 500.0, 50.0, 50.0]))
    assert s.mean() == pytest.approx(0, abs=1e-12)
    assert s.std() == pytest.approx(1)
    assert s[0] > s[1] and s[0] > s[2] and s[3] == s.min()


def test_covariates_and_hidden_columns():
    cov = h.covariate_matrix(_file())
    assert set(h.HIDDEN_COLUMNS) <= set(cov.columns)
    assert cov.shape[1] == 15
    assert not cov.isna().any().any()


def test_build_setups_restricts_file_rules_to_the_campaign():
    df = _file()
    sub, setups = h.build_setups(df, "womens")
    assert set(sub["arm"]) == {"womens", "control"}
    assert set(setups) == {"P", "A", "B-mild", "B-strong", "B-hidden"}
    a = setups["A"].scenario
    assert a.deterministic and a.cutoff is not None
    assert np.array_equal(a.prob == 1, a.running >= a.cutoff)
    # Rules come from the whole file, so the share targeted in a campaign is close to 30%.
    for s in setups.values():
        assert s.scenario.prob.mean() == pytest.approx(0.30, abs=0.03)
        assert len(s.scenario.prob) == len(sub) == s.covariates.shape[0]
    assert setups["B-hidden"].covariates.shape[1] == setups["B-strong"].covariates.shape[1] - 2
    hidden, strong = setups["B-hidden"].scenario.prob, setups["B-strong"].scenario.prob
    np.testing.assert_array_equal(hidden, strong)


def test_campaign_seeds_differ():
    assert campaign_seed("mens") != campaign_seed("womens")


def test_run_study_on_a_campaign_produces_every_output():
    df = _file(4_000)
    sub, setups = h.build_setups(df, "mens")
    t = h.treatment(sub, "mens")
    y = sub["visit"].to_numpy(float)
    res = run_study(y, t, setups, n_draws=2, seed=1, bandwidths=(20.0,), log=False)
    assert set(res.draws["scenario"]) == set(setups)
    assert res.draws["method"].str.startswith("regression discontinuity").any()
    assert len(res.draw_truths) == 2 * len(setups)
    assert set(res.hidden_paired["scenario"]) == {"B-strong"}
    assert set(res.truth["truth"]) == {"ATT", "near cut-off"}
