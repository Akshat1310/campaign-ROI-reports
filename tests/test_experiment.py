import numpy as np
import pandas as pd
import pytest

from uplift.experiment import (
    bootstrap_diff,
    covariate_matrix,
    cuped,
    diff_in_means,
    lin_adjusted,
    logistic_ame,
    smd_table,
    srm_test,
    variance_reduction,
    wald_proportions,
)


def test_smd_matches_hand_calculation():
    df = pd.DataFrame({"t": [1, 1, 1, 0, 0, 0], "x": [2.0, 4.0, 6.0, 1.0, 2.0, 3.0]})
    # means 4 and 2; sample variances 4 and 1 -> pooled sd sqrt(2.5)
    smd = smd_table(df, "t", ["x"]).loc[0, "smd"]
    assert smd == pytest.approx(2 / np.sqrt(2.5))


def test_smd_is_zero_for_identical_arms():
    df = pd.DataFrame({"t": [1, 1, 0, 0], "x": [1.0, 3.0, 1.0, 3.0]})
    assert smd_table(df, "t", ["x"]).loc[0, "smd"] == pytest.approx(0)


def test_srm_balanced_and_imbalanced():
    assert srm_test(500, 500) == (0.0, 1.0)
    chi2, p = srm_test(600, 400)
    assert chi2 == pytest.approx(40.0)  # (100^2 + 100^2) / 500
    assert p < 1e-6


def test_wald_matches_formula():
    y = np.array([1, 1, 1, 0, 1, 0, 0, 0])
    t = np.array([1, 1, 1, 1, 0, 0, 0, 0])
    est = wald_proportions(y, t)
    assert est.estimate == pytest.approx(0.75 - 0.25)
    assert est.se == pytest.approx(np.sqrt(0.75 * 0.25 / 4 + 0.25 * 0.75 / 4))


def _experiment(n=40_000, effect=0.05, seed=1):
    """Randomized binary-outcome experiment whose true ATE is `effect`."""
    rng = np.random.default_rng(seed)
    x = rng.gamma(2.0, 2.0, n)  # skewed pre-period activity
    t = rng.integers(0, 2, n)
    p0 = np.clip(0.2 + 0.05 * x, 0, 0.9)
    y = rng.binomial(1, np.clip(p0 + effect * t, 0, 1))
    return y, t, x


def test_bootstrap_is_reproducible_and_close_to_wald():
    y, t, _ = _experiment()
    a, draws_a = bootstrap_diff(y, t, n_boot=400, seed=7)
    b, draws_b = bootstrap_diff(y, t, n_boot=400, seed=7)
    np.testing.assert_array_equal(draws_a, draws_b)
    wald = wald_proportions(y, t)
    assert a.ci_low < a.estimate < a.ci_high
    assert a.se == pytest.approx(wald.se, rel=0.15)


def test_cuped_keeps_the_effect_and_reduces_variance():
    y, t, x = _experiment()
    plain = diff_in_means(y, t)
    adjusted, theta = cuped(y, t, x)
    assert theta > 0
    assert adjusted.estimate == pytest.approx(0.05, abs=0.015)
    assert adjusted.se < plain.se
    # CUPED removes the share of variance explained by x: about corr(x, y)^2
    rho2 = np.corrcoef(x, y)[0, 1] ** 2
    assert variance_reduction(adjusted, plain) == pytest.approx(rho2, abs=0.02)


def test_lin_and_logistic_recover_known_effect():
    y, t, x = _experiment(n=60_000)
    covs = pd.DataFrame({"x": x, "x2": x**2})
    lin = lin_adjusted(y, t, covs)
    logit = logistic_ame(y, t, covs)
    for est in (lin, logit):
        assert est.ci_low < 0.05 < est.ci_high
        assert est.se < diff_in_means(y, t).se


def test_no_effect_gives_interval_around_zero():
    y, t, x = _experiment(effect=0.0, seed=3)
    est = lin_adjusted(y, t, pd.DataFrame({"x": x}))
    assert est.ci_low < 0 < est.ci_high


def test_covariate_matrix_handles_missing_and_categories():
    df = pd.DataFrame(
        {
            **{
                c: [1.0, 2.0, 3.0]
                for c in [
                    "frequency",
                    "frequency_30d",
                    "frequency_90d",
                    "monetary",
                    "monetary_30d",
                    "monetary_90d",
                    "avg_receipt_value",
                    "median_receipt_value",
                    "points_received",
                    "points_spent",
                    "store_count",
                    "recency_days",
                    "avg_basket_size",
                    "share_receipts_points_spent",
                    "days_since_first_issue",
                    "days_since_first_purchase",
                ]
            },
            "avg_days_between_receipts": [1.0, None, 2.0],
            "own_brand_share": [0.1, 0.2, 0.3],
            "alcohol_share": [0.0, 0.1, 0.0],
            "redeemed_by_ref_date": [True, False, True],
            "gender": ["F", "M", "U"],
            "age_band": ["14-24", "unknown", "65+"],
        }
    )
    m = covariate_matrix(df)
    assert m["avg_days_between_receipts_missing"].tolist() == [0.0, 1.0, 0.0]
    assert m["avg_days_between_receipts"].tolist() == [1.0, 0.0, 2.0]
    assert "product_shares_missing" not in m  # constant, dropped
    assert {"gender_M", "gender_U"} <= set(m.columns)
    assert m["log1p_monetary"].iloc[0] == pytest.approx(np.log(2))
    assert not m.isna().any().any()
