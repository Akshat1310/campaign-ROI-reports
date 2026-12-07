"""Observational benchmark: impose a targeting rule on the experiment, then score the usual
campaign-measurement methods against the experimental effect among the targeted.

Construction (docs/decisions.md, Phase 4): a client is "targeted" by the rule; the
observational data set keeps targeted clients from the SMS arm (as the treated group) and
untargeted clients from the control arm (as the comparison group). The truth is the
experimental effect among the clients the rule targets, estimated from the random split.

All effects are on the probability scale (0.0332 = +3.32 percentage points).
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import optimize, special
from sklearn.linear_model import LogisticRegression

from uplift import SEED
from uplift.experiment import Z95, Estimate

PS_CLIP = (0.01, 0.99)
CALIPER_SD = 0.2


# --------------------------------------------------------------------------- targeting rules


def percentile_rank(x: np.ndarray) -> np.ndarray:
    """Position of each value in the sample on a 0-100 scale: 100 * (ordinal rank - 1) / n.
    Ties are broken by order, so exactly the top k values sit at or above 100 * (n - k) / n."""
    x = np.asarray(x, dtype=float)
    order = np.argsort(x, kind="stable")
    ranks = np.empty(len(x))
    ranks[order] = np.arange(len(x))
    return 100 * ranks / len(x)


def activity_score(frequency_90d: np.ndarray, monetary_90d: np.ndarray) -> np.ndarray:
    """Mean of the standardized log(1 + x) of 90-day receipts and 90-day spend, rescaled to
    mean 0 and SD 1."""
    parts = [np.log1p(np.asarray(v, dtype=float)) for v in (frequency_90d, monetary_90d)]
    z = sum((p - p.mean()) / p.std() for p in parts) / 2
    return (z - z.mean()) / z.std()


def logistic_targeting(score: np.ndarray, beta: float, share: float) -> np.ndarray:
    """Targeting probability e(x) = expit(alpha + beta * score), with alpha solved so the mean
    probability equals `share`."""
    score = np.asarray(score, dtype=float)

    def gap(alpha: float) -> float:
        return special.expit(alpha + beta * score).mean() - share

    alpha = optimize.brentq(gap, -50, 50, xtol=1e-12)
    return special.expit(alpha + beta * score)


@dataclass(frozen=True)
class Scenario:
    """A targeting rule. `prob` is each client's probability of being targeted (0/1 for a
    deterministic rule). `running` and `cutoff` are set for rules that allow an RD check."""

    name: str
    prob: np.ndarray
    running: np.ndarray | None = None
    cutoff: float | None = None

    @property
    def deterministic(self) -> bool:
        return bool(np.all((self.prob == 0) | (self.prob == 1)))


def model_matrix(covariates: pd.DataFrame, min_count: int = 30) -> np.ndarray:
    """Standardized covariates for the benchmark models. Indicator columns that are 1 (or 0)
    for fewer than `min_count` clients are dropped: in a resample such a column can single
    out one client, whose leverage of 1 breaks the HC2 standard error."""
    keep = []
    for col in covariates.columns:
        v = covariates[col]
        binary = set(v.unique()) <= {0.0, 1.0}
        if binary and min(int(v.sum()), int((1 - v).sum())) < min_count:
            continue
        keep.append(col)
    z = covariates[keep]
    return ((z - z.mean()) / z.std()).to_numpy(float)


# --------------------------------------------------------------------------- truth


def targeted_effect(y: np.ndarray, t: np.ndarray, prob: np.ndarray) -> Estimate:
    """Experimental effect among the targeted (ATT): difference in arm means, each client
    weighted by their targeting probability. For a 0/1 rule this is the plain difference
    inside the targeted group. SE by linearization of the two weighted means."""
    y, t, w = np.asarray(y, float), np.asarray(t).astype(bool), np.asarray(prob, float)
    parts = []
    for arm in (t, ~t):
        wa, ya = w[arm], y[arm]
        mean = (wa * ya).sum() / wa.sum()
        var = (wa**2 * (ya - mean) ** 2).sum() / wa.sum() ** 2
        parts.append((mean, var))
    est = parts[0][0] - parts[1][0]
    return Estimate.from_se("experimental ATT", est, np.sqrt(parts[0][1] + parts[1][1]))


def band_effect(
    y: np.ndarray, t: np.ndarray, running: np.ndarray, cutoff: float, half_width: float
):
    """Experimental effect for clients whose running variable lies within +/- half_width of the
    cut-off (both sides, both arms): the target of the RD check."""
    near = np.abs(np.asarray(running) - cutoff) < half_width
    return targeted_effect(y, t, near.astype(float))


# --------------------------------------------------------------------------- estimators


def _two_means(r1: np.ndarray, r0: np.ndarray, w0: np.ndarray | None = None):
    """mean(r1) - weighted mean(r0), with the linearized SE of the two independent means."""
    m1, v1 = r1.mean(), r1.var(ddof=1) / len(r1)
    w0 = np.ones(len(r0)) if w0 is None else w0
    m0 = (w0 * r0).sum() / w0.sum()
    v0 = (w0**2 * (r0 - m0) ** 2).sum() / w0.sum() ** 2
    return m1 - m0, np.sqrt(v1 + v0)


def naive(y: np.ndarray, t: np.ndarray) -> Estimate:
    """Targeted buyers' rate minus untargeted buyers' rate."""
    est, se = _two_means(y[t], y[~t])
    return Estimate.from_se("naive difference", est, se)


def regression_att(y: np.ndarray, t: np.ndarray, x: np.ndarray) -> Estimate:
    """OLS imputation: fit y ~ x on the comparison group, predict each targeted client's
    no-SMS outcome, ATT = mean(y - prediction) over the targeted. The SE adds the residual
    variance of the targeted to the HC2 uncertainty of the coefficients at the targeted
    mean of x."""
    # A column can be constant in the comparison group: a rare flag in a resample, or a
    # spend band that only targeted clients reach under a cut-off rule. It then carries no
    # information and is dropped (as R's lm aliases it). Tested with max - min, which is
    # exact: the floating-point SD of a constant column can be ~1e-17 rather than 0, and
    # keeping it makes the design singular and the coefficients explode.
    x = x[:, np.ptp(x[~t], axis=0) > 0]
    x1 = np.column_stack([np.ones(len(x)), x])
    fit = sm.OLS(y[~t], x1[~t]).fit(cov_type="HC2")
    resid = y[t] - x1[t] @ fit.params
    xbar = x1[t].mean(axis=0)
    var = resid.var(ddof=1) / t.sum() + xbar @ fit.cov_params() @ xbar
    return Estimate.from_se("regression adjustment", resid.mean(), np.sqrt(var))


def _logit(x: np.ndarray, y: np.ndarray) -> LogisticRegression:
    """Logistic regression with scikit-learn defaults (L2, C = 1). On standardized covariates
    and ~10^5 rows the penalty is negligible, except under separation, where it keeps the
    coefficients finite."""
    return LogisticRegression(max_iter=1000).fit(x, y)


def propensity_logit(x: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Linear predictor (log-odds) of being targeted."""
    return _logit(x, t).decision_function(x)


def psm_att(y: np.ndarray, t: np.ndarray, ps_logit: np.ndarray) -> tuple[Estimate, float]:
    """1:1 nearest-neighbour matching on the propensity log-odds, with replacement, caliper
    0.2 SD of the log-odds. Targeted clients with no comparison client inside the caliper are
    dropped. SE: Abadie-Imbens (2006) form, with each comparison client's outcome variance
    taken from its nearest comparison neighbour. Returns the estimate and the share of
    targeted clients matched."""
    caliper = CALIPER_SD * ps_logit.std()
    c_idx = np.flatnonzero(~t)
    order = np.argsort(ps_logit[c_idx], kind="stable")
    c_sorted, c_ps = c_idx[order], ps_logit[c_idx][order]

    tp = ps_logit[t]
    pos = np.searchsorted(c_ps, tp)
    left, right = np.clip(pos - 1, 0, len(c_ps) - 1), np.clip(pos, 0, len(c_ps) - 1)
    take_right = np.abs(c_ps[right] - tp) < np.abs(c_ps[left] - tp)
    nearest = np.where(take_right, right, left)
    ok = np.abs(c_ps[nearest] - tp) <= caliper
    matched = c_sorted[nearest[ok]]

    y1 = y[t][ok]
    diffs = y1 - y[matched]
    est, n1 = diffs.mean(), len(diffs)

    # Conditional variance of each comparison client: half the squared outcome gap to its
    # nearest other comparison client on the log-odds.
    yc = y[c_sorted]
    gap_prev = np.r_[np.inf, np.diff(c_ps)]
    gap_next = np.r_[np.diff(c_ps), np.inf]
    nb = np.where(gap_prev <= gap_next, np.arange(len(c_ps)) - 1, np.arange(len(c_ps)) + 1)
    sigma2 = 0.5 * (yc - yc[np.clip(nb, 0, len(c_ps) - 1)]) ** 2
    k = np.bincount(nearest[ok], minlength=len(c_ps))
    var = (((diffs - est) ** 2).sum() + ((k**2 - k) * sigma2).sum()) / n1**2
    return Estimate.from_se("propensity matching", est, np.sqrt(var)), n1 / t.sum()


def _odds_weights(ps_logit: np.ndarray) -> np.ndarray:
    e = np.clip(special.expit(ps_logit), *PS_CLIP)
    return e / (1 - e)


def ipw_att(y: np.ndarray, t: np.ndarray, ps_logit: np.ndarray) -> Estimate:
    """Inverse-probability weighting for the ATT: targeted weight 1, comparison weight
    e / (1 - e), normalized (Hajek); propensity clipped to [0.01, 0.99]."""
    w = _odds_weights(ps_logit)[~t]
    est, se = _two_means(y[t], y[~t], w)
    return Estimate.from_se("inverse-probability weighting", est, se)


def aipw_att(y: np.ndarray, t: np.ndarray, ps_logit: np.ndarray, x: np.ndarray) -> Estimate:
    """Doubly robust ATT: logistic outcome model m0(x) fitted on the comparison group, then
    mean over targeted of (y - m0) minus the odds-weighted mean over comparison of (y - m0).
    Consistent if either the propensity or the outcome model is right."""
    m0 = _logit(x[~t], y[~t]).predict_proba(x)[:, 1]
    w = _odds_weights(ps_logit)[~t]
    r = y - m0
    est, se = _two_means(r[t], r[~t], w)
    return Estimate.from_se("doubly robust (AIPW)", est, se)


def rd_local_linear(
    y: np.ndarray, running: np.ndarray, cutoff: float, bandwidth: float, order: int = 1
) -> Estimate:
    """Sharp RD: weighted least squares of y on a polynomial of (r - c) of degree `order`,
    with separate coefficients either side, within the bandwidth, triangular kernel; the jump
    at the cut-off is the coefficient on `above`. HC1 standard error.

    order = 1 is the conventional local-linear estimate. order = 2 at the same bandwidth gives
    the robust bias-corrected interval of Calonico, Cattaneo & Titiunik (2014) with pilot
    bandwidth b = h, for which the bias-corrected estimate and its robust SE equal the
    local-quadratic estimate and its SE."""
    d = np.asarray(running, float) - cutoff
    inside = np.abs(d) < bandwidth
    d, yy = d[inside], np.asarray(y, float)[inside]
    above = (d >= 0).astype(float)
    powers = [d**k for k in range(1, order + 1)]
    design = np.column_stack([np.ones(len(d)), above, *powers, *(above * p for p in powers)])
    fit = sm.WLS(yy, design, weights=1 - np.abs(d) / bandwidth).fit(cov_type="HC1")
    label = "regression discontinuity" if order == 1 else "regression discontinuity, robust"
    return Estimate.from_se(f"{label} (h = {bandwidth:g})", fit.params[1], fit.bse[1])


# --------------------------------------------------------------------------- one draw


@dataclass(frozen=True)
class Draw:
    """The observational data set of one draw: rows of the experiment frame and the treated flag."""

    rows: np.ndarray
    treated: np.ndarray


def _resample_rows(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Stratified bootstrap: resample clients with replacement within each arm."""
    return np.concatenate(
        [rng.choice(np.flatnonzero(arm), size=arm.sum(), replace=True) for arm in (t, ~t)]
    )


def _draw_seeds(seed: int, name: str, n_draws: int) -> list[np.random.SeedSequence]:
    return np.random.SeedSequence([seed, zlib.crc32(name.encode())]).spawn(n_draws)


def observational_draw(
    t: np.ndarray, prob: np.ndarray, rng: np.random.Generator, bootstrap: bool
) -> Draw:
    """Resample clients within each experiment arm (if `bootstrap`), target each with its
    probability, keep targeted SMS-arm clients (treated) and untargeted control-arm clients."""
    t = np.asarray(t).astype(bool)
    rows = _resample_rows(t, rng) if bootstrap else np.arange(len(t))
    targeted = rng.random(len(rows)) < prob[rows]
    keep = targeted == t[rows]
    return Draw(rows=rows[keep], treated=t[rows][keep])


def estimate_all(
    y: np.ndarray,
    x: np.ndarray,
    draw: Draw,
    running: np.ndarray | None = None,
    cutoff: float | None = None,
    bandwidths: tuple[float, ...] = (),
) -> tuple[list[Estimate], dict[str, float]]:
    """Every estimator on one observational data set, plus overlap diagnostics."""
    yy, xx, tt = y[draw.rows], x[draw.rows], draw.treated
    ps = propensity_logit(xx, tt)
    psm, matched_share = psm_att(yy, tt, ps)
    results = [
        naive(yy, tt),
        regression_att(yy, tt, xx),
        psm,
        ipw_att(yy, tt, ps),
        aipw_att(yy, tt, ps, xx),
    ]
    if running is not None:
        rr = running[draw.rows]
        results += [rd_local_linear(yy, rr, cutoff, h, k) for k in (1, 2) for h in bandwidths]
    w = _odds_weights(ps)[~tt]
    e = special.expit(ps)
    diag = {
        "n_treated": int(tt.sum()),
        "n_comparison": int((~tt).sum()),
        "psm_matched_share": matched_share,
        "ipw_ess_comparison": w.sum() ** 2 / (w**2).sum(),
        "share_treated_ps_above_099": float((e[tt] > PS_CLIP[1]).mean()),
    }
    return results, diag


# --------------------------------------------------------------------------- repeated draws


def run_scenario(
    y: np.ndarray,
    t: np.ndarray,
    x: np.ndarray,
    scenario: Scenario,
    n_draws: int,
    seed: int = SEED,
    bandwidths: tuple[float, ...] = (),
    n_jobs: int = 1,
) -> pd.DataFrame:
    """Run every estimator on `n_draws` stratified bootstrap resamples of the experiment, each
    with a fresh draw of the targeting rule. One row per draw x method, with diagnostics."""
    y, t, x = np.asarray(y, float), np.asarray(t).astype(bool), np.asarray(x, float)
    seeds = _draw_seeds(seed, scenario.name, n_draws)

    def one(i: int) -> list[dict]:
        rng = np.random.default_rng(seeds[i])
        draw = observational_draw(t, scenario.prob, rng, bootstrap=True)
        ests, diag = estimate_all(y, x, draw, scenario.running, scenario.cutoff, bandwidths)
        return [{"scenario": scenario.name, "draw": i, **e.__dict__, **diag} for e in ests]

    if n_jobs == 1:
        rows = [r for i in range(n_draws) for r in one(i)]
    else:
        from joblib import Parallel, delayed

        rows = [
            r
            for part in Parallel(n_jobs=n_jobs)(delayed(one)(i) for i in range(n_draws))
            for r in part
        ]
    return pd.DataFrame(rows)


def draw_truths(
    y: np.ndarray,
    t: np.ndarray,
    scenario: Scenario,
    n_draws: int,
    seed: int = SEED,
    band_half_width: float | None = None,
) -> pd.DataFrame:
    """The experimental truth inside each bootstrap resample of `run_scenario` (same seeds,
    so the same resampled clients): the targeted effect and, for a rule with a cut-off, the
    effect near the cut-off. The spread of (estimate - truth) across draws is the sampling
    uncertainty of a measured bias, which includes the noise of the experimental truth."""
    y, t = np.asarray(y, float), np.asarray(t).astype(bool)
    rows_out = []
    for i, ss in enumerate(_draw_seeds(seed, scenario.name, n_draws)):
        rows = _resample_rows(t, np.random.default_rng(ss))
        rec = {
            "scenario": scenario.name,
            "draw": i,
            "truth_att": targeted_effect(y[rows], t[rows], scenario.prob[rows]).estimate,
        }
        if band_half_width is not None and scenario.running is not None:
            rec["truth_band"] = band_effect(
                y[rows], t[rows], scenario.running[rows], scenario.cutoff, band_half_width
            ).estimate
        rows_out.append(rec)
    return pd.DataFrame(rows_out)


def score(draws: pd.DataFrame, truth: dict[str, float]) -> pd.DataFrame:
    """Bias, RMSE and 95% CI coverage per scenario x method against `truth[scenario]`, with
    Monte Carlo standard errors for bias and coverage."""
    d = draws.assign(truth=draws["scenario"].map(truth))
    d["error"] = d["estimate"] - d["truth"]
    d["covered"] = (d["ci_low"] <= d["truth"]) & (d["truth"] <= d["ci_high"])
    if "truth_draw" in d:
        d["paired_error"] = d["estimate"] - d["truth_draw"]
    g = d.groupby(["scenario", "method"], sort=False)
    out = g.agg(
        truth=("truth", "first"),
        mean_estimate=("estimate", "mean"),
        bias=("error", "mean"),
        sd=("estimate", "std"),
        rmse=("error", lambda e: np.sqrt((e**2).mean())),
        coverage=("covered", "mean"),
        mean_se=("se", "mean"),
        draws=("draw", "count"),
    ).reset_index()
    out["bias_mcse"] = out["sd"] / np.sqrt(out["draws"])
    out["coverage_mcse"] = np.sqrt(out["coverage"] * (1 - out["coverage"]) / out["draws"])
    if "truth_draw" in d:
        # Sampling SE of the measured bias: the spread of estimate minus the experimental truth
        # computed on the same resample. A bias whose interval contains 0 is not
        # distinguishable from the noise of the experiment.
        se = g["paired_error"].std().to_numpy()
        out["bias_se"] = se
        out["bias_ci_low"] = out["bias"] - Z95 * se
        out["bias_ci_high"] = out["bias"] + Z95 * se
    return out


# --------------------------------------------------------------------------- holdout sizing (Q5)


def holdout_precision(
    p1: float, p0: float, n: int, shares: list[float], effect: float
) -> pd.DataFrame:
    """For a campaign list of n clients with a share held out: Wald SE and 95% CI half-width
    of the effect, minimum detectable effect at 80% power (two-sided 5%), power to detect
    `effect`, and incremental buyers forgone by not messaging the holdout."""
    z80 = 0.8416212335729143
    rows = []
    for h in shares:
        n0, n1 = n * h, n * (1 - h)
        se = np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
        power = special.ndtr(effect / se - Z95) + special.ndtr(-effect / se - Z95)
        rows.append(
            {
                "holdout_share": h,
                "n_holdout": round(n0),
                "se": se,
                "ci_half_width": Z95 * se,
                "mde_80": (Z95 + z80) * se,
                "power": power,
                "forgone_incremental_buyers": n0 * effect,
            }
        )
    return pd.DataFrame(rows)


def holdout_subsample(
    y: np.ndarray,
    t: np.ndarray,
    n: int,
    shares: list[float],
    truth: float,
    n_draws: int,
    seed: int = SEED,
) -> pd.DataFrame:
    """Empirical check of holdout_precision: for each share h, draw (1 - h) n SMS-arm and h n
    control-arm clients with replacement (the experiment stands in for the population, and a
    list of n can be larger than one arm), compute the Wald interval, and record its width,
    whether it covers `truth`, and whether it excludes zero."""
    from uplift.experiment import wald_proportions

    y, t = np.asarray(y, float), np.asarray(t).astype(bool)
    i1, i0 = np.flatnonzero(t), np.flatnonzero(~t)
    rng = np.random.default_rng(seed)
    rows = []
    for h in shares:
        n0, n1 = round(n * h), n - round(n * h)
        for b in range(n_draws):
            rows_b = np.concatenate(
                [rng.choice(i1, n1, replace=True), rng.choice(i0, n0, replace=True)]
            )
            e = wald_proportions(y[rows_b], t[rows_b])
            rows.append(
                {
                    "holdout_share": h,
                    "draw": b,
                    "estimate": e.estimate,
                    "ci_half_width": (e.ci_high - e.ci_low) / 2,
                    "covered": e.ci_low <= truth <= e.ci_high,
                    "significant": e.ci_low > 0,
                }
            )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- attribution (Q2)


def attribution_gap(
    y: np.ndarray,
    t: np.ndarray,
    value: np.ndarray,
    in_campaign: np.ndarray,
    n_boot: int = 2000,
    seed: int = SEED,
) -> pd.DataFrame:
    """Attributed vs incremental buyers and revenue-equivalent for the clients in a campaign.

    Attributed = every SMS-arm campaign client who bought (what a "conversions after send"
    report credits). Incremental = experimental effect among campaign clients x number sent.
    Revenue-equivalent weights each buyer by `value` (pre-period average receipt). Percentile
    bootstrap CIs, resampling within arm."""
    y, t = np.asarray(y, float), np.asarray(t).astype(bool)
    v, c = np.asarray(value, float), np.asarray(in_campaign).astype(bool)
    y1, y0 = y[t & c], y[~t & c]
    v1, v0 = v[t & c], v[~t & c]
    n_sent = len(y1)

    def stats_(a1: np.ndarray, a0: np.ndarray, b1: np.ndarray, b0: np.ndarray) -> np.ndarray:
        inc_buyers = (a1.mean() - a0.mean()) * n_sent
        inc_value = ((a1 * b1).mean() - (a0 * b0).mean()) * n_sent
        att_buyers, att_value = a1.sum(), (a1 * b1).sum()
        return np.array(
            [
                att_buyers,
                inc_buyers,
                att_buyers / inc_buyers,
                att_value,
                inc_value,
                att_value / inc_value,
            ]
        )

    point = stats_(y1, y0, v1, v0)
    rng = np.random.default_rng(seed)
    boots = np.empty((n_boot, len(point)))
    for b in range(n_boot):
        s1, s0 = rng.integers(0, len(y1), len(y1)), rng.integers(0, len(y0), len(y0))
        boots[b] = stats_(y1[s1], y0[s0], v1[s1], v0[s0])
    lo, hi = np.percentile(boots, [2.5, 97.5], axis=0)
    names = [
        "attributed buyers",
        "incremental buyers",
        "attributed / incremental (buyers)",
        "attributed revenue-equivalent",
        "incremental revenue-equivalent",
        "attributed / incremental (revenue)",
    ]
    return pd.DataFrame(
        {"measure": names, "value": point, "ci_low": lo, "ci_high": hi, "n_sent": n_sent}
    )


ESTIMATOR_ORDER: list[str] = [
    "naive difference",
    "regression adjustment",
    "propensity matching",
    "inverse-probability weighting",
    "doubly robust (AIPW)",
]


# --------------------------------------------------------------------------- diagnostics


def _smd(x1: np.ndarray, x0: np.ndarray, w0: np.ndarray | None = None) -> np.ndarray:
    """SMD per column; the denominator is always the unweighted pooled SD of the two groups
    before adjustment, so the before / after values are comparable."""
    w0 = np.ones(len(x0)) if w0 is None else w0
    m0 = (w0[:, None] * x0).sum(axis=0) / w0.sum()
    pooled = np.sqrt((x1.var(axis=0, ddof=1) + x0.var(axis=0, ddof=1)) / 2)
    return np.where(pooled > 0, (x1.mean(axis=0) - m0) / np.where(pooled > 0, pooled, 1), 0.0)


def balance_diagnostics(
    covariates: pd.DataFrame, x: np.ndarray, draw: Draw
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """For one observational data set: SMD of every covariate before adjustment, after 1:1
    caliper matching (matched pairs) and after ATT odds weighting; and the propensity score of
    every client with its group, for overlap plots. `covariates` are the unstandardized
    columns shown in the table; `x` is the model matrix the propensity is fitted on."""
    t = draw.treated
    cov = covariates.to_numpy(float)[draw.rows]
    ps = propensity_logit(x[draw.rows], t)
    c_idx = np.flatnonzero(~t)
    order = np.argsort(ps[c_idx], kind="stable")
    c_sorted, c_ps = c_idx[order], ps[c_idx][order]
    tp = ps[t]
    pos = np.searchsorted(c_ps, tp)
    left, right = np.clip(pos - 1, 0, len(c_ps) - 1), np.clip(pos, 0, len(c_ps) - 1)
    nearest = np.where(np.abs(c_ps[right] - tp) < np.abs(c_ps[left] - tp), right, left)
    ok = np.abs(c_ps[nearest] - tp) <= CALIPER_SD * ps.std()
    x1, x0 = cov[t], cov[~t]
    table = pd.DataFrame(
        {
            "covariate": covariates.columns,
            "smd_before": _smd(x1, x0),
            "smd_matched": _smd(x1[ok], cov[c_sorted[nearest[ok]]]),
            "smd_weighted": _smd(x1, x0, _odds_weights(ps)[~t]),
        }
    )
    scores = pd.DataFrame({"propensity": special.expit(ps), "sent": t})
    return table, scores
