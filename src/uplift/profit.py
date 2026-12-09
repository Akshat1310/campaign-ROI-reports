"""Evaluate targeting scores on the test split and turn them into profit (docs/decisions.md
D40-D41, D44, D46).

Notation: y = purchase (0/1), t = SMS arm (0/1), v = the client's pre-period average receipt
value in roubles. Clients are ranked by a score, highest first; "depth" is the share of the
list targeted. Within the top of the ranking the random split still holds, so the difference
between arms is an unbiased estimate of the SMS effect on those clients.

The decision app imports this module too, so it needs only NumPy and pandas at import time;
scikit-uplift and the experiment module are imported inside the functions that use them.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd

from uplift import SEED

LIST_SIZE = 200_039
DEPTHS = np.round(np.arange(0, 101) / 100, 2)
GROSS_MARGIN = 0.246
SMS_COST = 3.0
MARGIN_GRID = (0.15, 0.20, 0.246, 0.30, 0.35)
COST_GRID = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0)
UPLIFT_AT = (0.10, 0.20, 0.30, 0.50)


def ranking(score: np.ndarray) -> np.ndarray:
    """Row order from highest to lowest score; ties keep their row order."""
    return np.argsort(-np.asarray(score, float), kind="stable")


def _cumulative(y, t, v, order):
    y, t, v = (np.asarray(a, float)[order] for a in (y, t, v))
    return {
        "n1": np.cumsum(t),
        "n0": np.cumsum(1 - t),
        "y1": np.cumsum(y * t),
        "y0": np.cumsum(y * (1 - t)),
        "vy1": np.cumsum(v * y * t),
        "vy0": np.cumsum(v * y * (1 - t)),
        "v1": np.cumsum(v * t),
        "v0": np.cumsum(v * (1 - t)),
        "vv": np.cumsum(v * v),
        "vvy": np.cumsum(v * v * y),
    }


def gain_by_depth(
    y,
    t,
    v,
    score,
    depths: np.ndarray = DEPTHS,
    list_size: int = LIST_SIZE,
    adjust: bool = False,
) -> pd.DataFrame:
    """For each depth: clients targeted on a list of `list_size`, effect on purchase rate,
    and incremental buyers and incremental revenue-equivalent (roubles) on that list.
    Depth 0 is 'send nothing'.

    adjust=True applies CUPED to the revenue-equivalent outcome v*y with covariate v (D43):
    within the top m clients, difference - theta * (difference in mean v), with
    theta = cov(v, v*y) / var(v) pooled over both arms. v is pre-period, so this removes
    noise without biasing the randomized comparison."""
    c = _cumulative(y, t, v, ranking(score))
    n = len(c["n1"])
    m = np.maximum(np.round(depths * n).astype(int), 1) - 1
    with np.errstate(invalid="ignore", divide="ignore"):
        effect = c["y1"][m] / c["n1"][m] - c["y0"][m] / c["n0"][m]
        rev_effect = c["vy1"][m] / c["n1"][m] - c["vy0"][m] / c["n0"][m]
        if adjust:
            k = c["n1"][m] + c["n0"][m]
            sx, sy = c["v1"][m] + c["v0"][m], c["vy1"][m] + c["vy0"][m]
            cov = c["vvy"][m] - sx * sy / k
            var = c["vv"][m] - sx * sx / k
            theta = np.where(var > 0, cov / var, 0.0)
            rev_effect = rev_effect - theta * (c["v1"][m] / c["n1"][m] - c["v0"][m] / c["n0"][m])
    targeted = depths * list_size
    effect = np.where(depths == 0, 0.0, np.nan_to_num(effect))
    rev_effect = np.where(depths == 0, 0.0, np.nan_to_num(rev_effect))
    return pd.DataFrame(
        {
            "depth": depths,
            "targeted": targeted,
            "effect": effect,
            "incremental_buyers": effect * targeted,
            "incremental_revenue": rev_effect * targeted,
        }
    )


def profit(gain: pd.DataFrame, margin: float = GROSS_MARGIN, cost: float = SMS_COST) -> np.ndarray:
    """Profit in roubles: margin x incremental revenue-equivalent - SMS cost x messages sent."""
    return margin * gain["incremental_revenue"].to_numpy() - cost * gain["targeted"].to_numpy()


def break_even_uplift(
    mean_value: float, margin: float = GROSS_MARGIN, cost: float = SMS_COST
) -> float:
    """Smallest effect on purchase probability at which one SMS pays for itself, when an
    incremental purchase is worth one average receipt: cost / (margin x value)."""
    return cost / (margin * mean_value)


def gain_from_curve(curve: pd.DataFrame, list_size: float = LIST_SIZE) -> pd.DataFrame:
    """The gain table from a stored curve (one row per depth, `revenue_effect` per client
    targeted), as exported for the Excel model, Power BI and the app (D44, D46)."""
    depth = curve["depth"].to_numpy(float)
    targeted = depth * list_size
    return pd.DataFrame(
        {
            "depth": depth,
            "targeted": targeted,
            "incremental_revenue": curve["revenue_effect"].to_numpy(float) * targeted,
        }
    )


def curve_profit(
    curve: pd.DataFrame, margin: float, cost: float, list_size: float = LIST_SIZE
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Profit by depth and its 95% interval from a stored curve. For margin > 0 profit is an
    increasing affine function of R(k), so its percentiles are margin x percentile(R) - cost x
    n(k) exactly (D44); `rev_low`/`rev_high` are percentiles of R per client on the list."""
    targeted = curve["depth"].to_numpy(float) * list_size
    point = margin * (curve["revenue_effect"].to_numpy(float) * targeted) - cost * targeted
    low = margin * (curve["rev_low"].to_numpy(float) * list_size) - cost * targeted
    high = margin * (curve["rev_high"].to_numpy(float) * list_size) - cost * targeted
    return point, low, high


def curve_gain_vs_all(
    curve: pd.DataFrame, margin: float, cost: float, list_size: float = LIST_SIZE
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Profit at each depth minus profit of sending to everyone, with the paired 95% interval
    (percentiles of R(k) - R(everyone) from the same resamples). The SMS cost saved by not
    messaging the rest of the list is fixed, so it shifts the interval without widening it."""
    point, _, _ = curve_profit(curve, margin, cost, list_size)
    everyone = point[np.argmax(curve["depth"].to_numpy(float))]
    targeted = curve["depth"].to_numpy(float) * list_size
    saved = cost * (list_size - targeted)
    low = margin * curve["rev_vs_all_low"].to_numpy(float) * list_size + saved
    high = margin * curve["rev_vs_all_high"].to_numpy(float) * list_size + saved
    return point - everyone, low, high


@dataclass(frozen=True)
class Optimum:
    depth: float
    profit: float


def optimum(gain: pd.DataFrame, margin: float = GROSS_MARGIN, cost: float = SMS_COST) -> Optimum:
    """Depth with the highest profit (the first one, if several tie); depth 0 is allowed."""
    p = profit(gain, margin, cost)
    i = int(np.argmax(p))
    return Optimum(float(gain["depth"].iloc[i]), float(p[i]))


def sensitivity_grid(
    gain: pd.DataFrame, margins=MARGIN_GRID, costs=COST_GRID, mean_value: float | None = None
) -> pd.DataFrame:
    rows = []
    for mg in margins:
        for cost in costs:
            opt = optimum(gain, mg, cost)
            row = {
                "margin": mg,
                "sms_cost": cost,
                "optimal_depth": opt.depth,
                "max_profit": opt.profit,
            }
            if mean_value is not None:
                row["break_even_uplift"] = break_even_uplift(mean_value, mg, cost)
            rows.append(row)
    return pd.DataFrame(rows)


def decile_table(y, t, v, score, n_bins: int = 10) -> pd.DataFrame:
    """Observed effect in each score decile (1 = highest score) with 95% Wald CIs, and the
    effect on revenue-equivalent per client."""
    from uplift.experiment import diff_in_means

    order = ranking(score)
    bins = np.empty(len(order), int)
    bins[order] = np.arange(len(order)) * n_bins // len(order) + 1
    y, t, v = (np.asarray(a, float) for a in (y, t, v))
    rows = []
    for b in range(1, n_bins + 1):
        s = bins == b
        est = diff_in_means(y[s], t[s])
        rev = diff_in_means(v[s] * y[s], t[s])
        rows.append(
            {
                "decile": b,
                "n_sms": int(t[s].sum()),
                "n_control": int((1 - t[s]).sum()),
                "rate_sms": y[s][t[s] == 1].mean(),
                "rate_control": y[s][t[s] == 0].mean(),
                "effect": est.estimate,
                "ci_low": est.ci_low,
                "ci_high": est.ci_high,
                "mean_receipt_value": v[s].mean(),
                "revenue_effect": rev.estimate,
                "revenue_effect_se": rev.se,
            }
        )
    return pd.DataFrame(rows)


def uplift_at(y, t, score, shares=UPLIFT_AT) -> pd.DataFrame:
    """Effect among the top share of clients by score, with 95% Wald CI."""
    from uplift.experiment import diff_in_means

    order = ranking(score)
    rows = []
    for k in shares:
        top = order[: int(round(k * len(order)))]
        est = diff_in_means(np.asarray(y)[top], np.asarray(t)[top])
        rows.append(
            {"share": k, "effect": est.estimate, "ci_low": est.ci_low, "ci_high": est.ci_high}
        )
    return pd.DataFrame(rows)


def qini(y, t, score) -> float:
    """Normalized Qini coefficient (scikit-uplift): area between the model's Qini curve and
    random targeting, divided by the same area for a perfect ranking."""
    from sklift.metrics import qini_auc_score

    with warnings.catch_warnings():
        # scikit-uplift 0.6 calls a scikit-learn helper deprecated in 1.8; results are unaffected.
        warnings.simplefilter("ignore", FutureWarning)
        return float(qini_auc_score(np.asarray(y), np.asarray(score, float), np.asarray(t)))


def _within_arm(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    idx1, idx0 = np.flatnonzero(t == 1), np.flatnonzero(t == 0)
    return np.concatenate([rng.choice(idx1, len(idx1)), rng.choice(idx0, len(idx0))])


@dataclass
class Bootstrap:
    qini: pd.DataFrame  # resample x score name
    profit: dict[str, np.ndarray]  # score name -> resample x depth


def bootstrap(
    y,
    t,
    v,
    scores: dict[str, np.ndarray],
    n_boot: int = 1000,
    seed: int = SEED,
    margin: float = GROSS_MARGIN,
    cost: float = SMS_COST,
    adjust: bool = False,
) -> Bootstrap:
    """Resample the test split within arm; every score is evaluated on the same resamples,
    so differences between scores (and between depths of one score) are paired."""
    y, t, v = (np.asarray(a) for a in (y, t, v))
    rng = np.random.default_rng(seed)
    q = {name: np.empty(n_boot) for name in scores}
    p = {name: np.empty((n_boot, len(DEPTHS))) for name in scores}
    for b in range(n_boot):
        idx = _within_arm(t, rng)
        for name, s in scores.items():
            q[name][b] = qini(y[idx], t[idx], s[idx])
            p[name][b] = profit(
                gain_by_depth(y[idx], t[idx], v[idx], s[idx], adjust=adjust), margin, cost
            )
    return Bootstrap(pd.DataFrame(q), p)


def recommended_depth(
    gain: pd.DataFrame,
    boot_profit: np.ndarray,
    margin: float = GROSS_MARGIN,
    cost: float = SMS_COST,
) -> float:
    """Shallowest depth whose paired 95% bootstrap interval of profit(depth) - profit(best)
    contains 0, where best is the depth that maximizes profit on the full test split."""
    best = int(np.argmax(profit(gain, margin, cost)))
    diff = boot_profit - boot_profit[:, [best]]
    lo, hi = np.percentile(diff, [2.5, 97.5], axis=0)
    ok = np.flatnonzero((lo <= 0) & (hi >= 0))
    return float(gain["depth"].iloc[ok[0]]) if len(ok) else float(gain["depth"].iloc[best])


def paired_interval(diff: np.ndarray) -> tuple[float, float]:
    """95% percentile interval of a paired bootstrap difference."""
    lo, hi = np.percentile(diff, [2.5, 97.5])
    return float(lo), float(hi)
