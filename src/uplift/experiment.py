"""Experiment readout: balance, sample-ratio check, effect estimates and intervals.

All effects are on the probability scale (0.0332 = +3.32 percentage points).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from uplift import SEED

Z95 = stats.norm.ppf(0.975)

# Pre-registered covariates (docs/decisions.md D12).
LOG_COLUMNS = [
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
]
PLAIN_COLUMNS = [
    "recency_days",
    "avg_basket_size",
    "share_receipts_points_spent",
    "days_since_first_issue",
    "days_since_first_purchase",
]
MAYBE_MISSING = {
    "avg_days_between_receipts": "avg_days_between_receipts_missing",
    "own_brand_share": "product_shares_missing",
    "alcohol_share": "product_shares_missing",
}
CATEGORICAL = ["gender", "age_band"]


@dataclass(frozen=True)
class Estimate:
    method: str
    estimate: float
    se: float
    ci_low: float
    ci_high: float

    @classmethod
    def from_se(cls, method: str, estimate: float, se: float) -> Estimate:
        return cls(method, estimate, se, estimate - Z95 * se, estimate + Z95 * se)


def smd_table(df: pd.DataFrame, treatment: str, columns: list[str]) -> pd.DataFrame:
    """Standardized mean difference per column: (mean_t - mean_c) / sqrt((var_t + var_c) / 2)."""
    t = df[treatment] == 1
    rows = []
    for col in columns:
        x_t, x_c = df.loc[t, col].dropna(), df.loc[~t, col].dropna()
        pooled_sd = np.sqrt((x_t.var(ddof=1) + x_c.var(ddof=1)) / 2)
        smd = (x_t.mean() - x_c.mean()) / pooled_sd if pooled_sd > 0 else 0.0
        rows.append({"covariate": col, "mean_t": x_t.mean(), "mean_c": x_c.mean(), "smd": smd})
    return pd.DataFrame(rows)


def srm_test(n_treatment: int, n_control: int, treatment_share: float = 0.5) -> tuple[float, float]:
    """Chi-square goodness-of-fit of arm sizes against the intended split; returns (chi2, p)."""
    n = n_treatment + n_control
    expected = [n * treatment_share, n * (1 - treatment_share)]
    chi2, p = stats.chisquare([n_treatment, n_control], expected)
    return float(chi2), float(p)


def diff_in_means(y: np.ndarray, t: np.ndarray, method: str = "difference") -> Estimate:
    """Difference in means with the unpooled (Welch) standard error; for 0/1 y this is the
    difference in proportions with the Wald standard error."""
    y, t = np.asarray(y, dtype=float), np.asarray(t).astype(bool)
    y1, y0 = y[t], y[~t]
    se = np.sqrt(y1.var(ddof=1) / len(y1) + y0.var(ddof=1) / len(y0))
    return Estimate.from_se(method, y1.mean() - y0.mean(), se)


def wald_proportions(y: np.ndarray, t: np.ndarray) -> Estimate:
    """Difference in proportions with the textbook Wald SE sqrt(p(1-p)/n) per arm."""
    y, t = np.asarray(y, dtype=float), np.asarray(t).astype(bool)
    p1, p0, n1, n0 = y[t].mean(), y[~t].mean(), t.sum(), (~t).sum()
    se = np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    return Estimate.from_se("difference (Wald)", p1 - p0, se)


def bootstrap_diff(
    y: np.ndarray,
    t: np.ndarray,
    n_boot: int = 2000,
    seed: int = SEED,
    chunk: int = 100,
) -> tuple[Estimate, np.ndarray]:
    """Percentile bootstrap of the difference in means, resampling clients within each arm
    (arm sizes fixed). Returns the estimate with its 95% percentile interval and the draws."""
    y, t = np.asarray(y, dtype=float), np.asarray(t).astype(bool)
    y1, y0 = y[t], y[~t]
    rng = np.random.default_rng(seed)
    draws = np.empty(n_boot)
    for start in range(0, n_boot, chunk):
        k = min(chunk, n_boot - start)
        m1 = y1[rng.integers(0, len(y1), size=(k, len(y1)))].mean(axis=1)
        m0 = y0[rng.integers(0, len(y0), size=(k, len(y0)))].mean(axis=1)
        draws[start : start + k] = m1 - m0
    low, high = np.percentile(draws, [2.5, 97.5])
    est = Estimate("difference (bootstrap)", y1.mean() - y0.mean(), draws.std(ddof=1), low, high)
    return est, draws


def cuped(y: np.ndarray, t: np.ndarray, x: np.ndarray) -> tuple[Estimate, float]:
    """CUPED: Y_adj = Y - theta (X - mean X), theta = cov(X, Y) / var(X) on the pooled sample.
    Returns the difference in means of Y_adj and theta."""
    y, x = np.asarray(y, dtype=float), np.asarray(x, dtype=float)
    theta = np.cov(x, y, ddof=1)[0, 1] / x.var(ddof=1)
    y_adj = y - theta * (x - x.mean())
    est = diff_in_means(y_adj, t, method="CUPED")
    return est, float(theta)


def covariate_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Pre-registered covariates (D12): log(1 + x) for heavy-tailed amounts and counts,
    missing indicators, and dummies for gender, age band and redemption status."""
    out = pd.DataFrame(index=df.index)
    for col in LOG_COLUMNS:
        out[f"log1p_{col}"] = np.log1p(df[col].astype(float).clip(lower=0))
    for col in PLAIN_COLUMNS:
        out[col] = df[col].astype(float)
    for col, flag in MAYBE_MISSING.items():
        out[col] = df[col].astype(float).fillna(0)
        out[flag] = df[col].isna().astype(float)
    out["redeemed_by_ref_date"] = df["redeemed_by_ref_date"].astype(float)
    dummies = pd.get_dummies(df[CATEGORICAL], drop_first=True, dtype=float)
    out = pd.concat([out, dummies], axis=1)
    # A flag with no variation (e.g. no missing values in a sample) carries no information.
    return out.loc[:, out.std() > 0]


def lin_adjusted(y: np.ndarray, t: np.ndarray, covariates: pd.DataFrame) -> Estimate:
    """Lin (2013): OLS of y on treatment, centred covariates and their interactions with
    treatment; HC2 robust SE. The treatment coefficient estimates the ATE."""
    x = covariates.to_numpy(dtype=float)
    xc = x - x.mean(axis=0)
    t = np.asarray(t, dtype=float)
    design = np.column_stack([np.ones(len(t)), t, xc, xc * t[:, None]])
    fit = sm.OLS(np.asarray(y, dtype=float), design).fit(cov_type="HC2")
    return Estimate.from_se("regression adjustment (Lin, LPM)", fit.params[1], fit.bse[1])


def logistic_ame(y: np.ndarray, t: np.ndarray, covariates: pd.DataFrame) -> Estimate:
    """Logistic regression of y on treatment and covariates; the ATE is the average marginal
    effect of treatment (mean of P(y=1 | t=1, x) - P(y=1 | t=0, x)), delta-method SE."""
    design = pd.concat(
        [
            pd.Series(np.asarray(t, dtype=float), index=covariates.index, name="treatment"),
            covariates,
        ],
        axis=1,
    )
    design = sm.add_constant(design, has_constant="add")
    fit = sm.Logit(np.asarray(y, dtype=float), design).fit(disp=False, maxiter=200)
    margeff = fit.get_margeff(at="overall", method="dydx", dummy=True)
    i = list(design.columns[1:]).index("treatment")
    return Estimate.from_se(
        "regression adjustment (logistic AME)", margeff.margeff[i], margeff.margeff_se[i]
    )


def variance_reduction(adjusted: Estimate, baseline: Estimate) -> float:
    """Share of the baseline variance removed by adjustment: 1 - (SE_adj / SE_base)^2."""
    return 1 - (adjusted.se / baseline.se) ** 2
