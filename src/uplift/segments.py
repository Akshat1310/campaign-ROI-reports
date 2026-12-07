"""Pre-registered segment effects (docs/decisions.md D37): effect per segment, a test of
equal effects within each family, and Holm's correction.

All effects are on the probability scale (0.0332 = +3.32 percentage points).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from uplift.experiment import diff_in_means

FAMILIES = [
    "spend_90d_quintile",
    "receipts_90d_band",
    "receipt_value_quintile",
    "age_band",
    "gender",
    "card_tenure_tertile",
    "redeemed_points",
]


def holm(pvalues: np.ndarray) -> np.ndarray:
    """Holm step-down adjusted p-values (monotone, capped at 1)."""
    p = np.asarray(pvalues, dtype=float)
    m = len(p)
    order = np.argsort(p)
    adjusted = np.minimum(1.0, (m - np.arange(m)) * p[order])
    adjusted = np.maximum.accumulate(adjusted)
    out = np.empty(m)
    out[order] = adjusted
    return out


def segment_effects(df: pd.DataFrame, families: list[str] = FAMILIES) -> pd.DataFrame:
    """One row per segment: arm sizes and purchase rates, effect with Wald 95% CI and
    two-sided p-value, and the Holm-adjusted p-value across every segment of every family."""
    rows = []
    for family in families:
        for level, g in df.groupby(family, sort=True):
            y, t = g["target"].to_numpy(), g["treatment_flg"].to_numpy()
            est = diff_in_means(y, t)
            rows.append(
                {
                    "family": family,
                    "level": level,
                    "n_sms": int(t.sum()),
                    "n_control": int((1 - t).sum()),
                    "rate_sms": y[t == 1].mean(),
                    "rate_control": y[t == 0].mean(),
                    "effect": est.estimate,
                    "se": est.se,
                    "ci_low": est.ci_low,
                    "ci_high": est.ci_high,
                    "p": 2 * stats.norm.sf(abs(est.estimate / est.se)),
                }
            )
    out = pd.DataFrame(rows)
    out["p_holm"] = holm(out["p"].to_numpy())
    out["put_off"] = (out["effect"] < 0) & (out["p_holm"] < 0.05)
    return out


def heterogeneity_tests(effects: pd.DataFrame) -> pd.DataFrame:
    """Wald chi-square test that a family's segment effects are equal:
    Q = sum w (e - e_bar)^2 with w = 1 / se^2 and e_bar the w-weighted mean, df = levels - 1.
    Segments are disjoint, so their estimates are independent. Holm across families."""
    rows = []
    for family, g in effects.groupby("family", sort=False):
        w = 1 / g["se"].to_numpy() ** 2
        e = g["effect"].to_numpy()
        pooled = np.sum(w * e) / np.sum(w)
        q = float(np.sum(w * (e - pooled) ** 2))
        dof = len(g) - 1
        rows.append(
            {
                "family": family,
                "levels": len(g),
                "chi2": q,
                "df": dof,
                "p": stats.chi2.sf(q, dof),
                "min_effect": e.min(),
                "max_effect": e.max(),
            }
        )
    out = pd.DataFrame(rows)
    out["p_holm"] = holm(out["p"].to_numpy())
    out["heterogeneous"] = out["p_holm"] < 0.05
    return out
