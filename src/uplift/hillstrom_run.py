"""Run the pre-registered Hillstrom replication (docs/decisions.md D28-D35) with the same
benchmark code as X5, and save every draw.

python -m uplift hillstrom  ->  data/results/hillstrom_*.csv
"""

from __future__ import annotations

import os
import zlib

import numpy as np
import pandas as pd

from uplift import SEED
from uplift import hillstrom as h
from uplift.benchmark import attribution_gap, holdout_precision
from uplift.benchmark_run import N_DRAWS, RESULTS, run_study
from uplift.experiment import diff_in_means, lin_adjusted

HOLDOUT_SHARES = [0.01, 0.02, 0.05, 0.10, 0.15, 0.20]
TOP_LIST_SHARES = [0.05, 0.10, 0.20, 0.30, 0.50]


def campaign_seed(campaign: str) -> int:
    """The project seed offset by a hash of the campaign name (D31), so the two campaigns'
    resamples and rule draws are independent."""
    return SEED + zlib.crc32(campaign.encode()) % 1_000_000


def readout(df: pd.DataFrame) -> pd.DataFrame:
    """Effect of each e-mail on each outcome (D28): difference in means with its Wald 95% CI,
    and the Lin regression adjustment on the D30 covariates."""
    rows = []
    for campaign in h.CAMPAIGNS:
        sub = df.iloc[h.campaign_rows(df, campaign)].reset_index(drop=True)
        t = h.treatment(sub, campaign)
        cov = h.covariate_matrix(sub)
        for outcome in h.OUTCOMES:
            y = sub[outcome].to_numpy(float)
            for est in (diff_in_means(y, t, "difference (Wald)"), lin_adjusted(y, t, cov)):
                rows.append(
                    {
                        "campaign": campaign,
                        "outcome": outcome,
                        "rate_email": y[t].mean(),
                        "rate_control": y[~t].mean(),
                        "n_email": int(t.sum()),
                        "n_control": int((~t).sum()),
                        **est.__dict__,
                    }
                )
    return pd.DataFrame(rows)


def attribution(sub: pd.DataFrame, t: np.ndarray, setups: dict, campaign: str) -> pd.DataFrame:
    """D33: attributed vs incremental visitors, buyers and observed revenue, for the actual
    send and for the top-30% list."""
    lists = {"actual send": np.ones(len(sub), bool), "A: top 30%": setups["A"].scenario.prob == 1}
    visit, conv = sub["visit"].to_numpy(float), sub["conversion"].to_numpy(float)
    spend = sub["spend"].to_numpy(float)
    parts = []
    for name, members in lists.items():
        v = attribution_gap(visit, t, np.ones(len(sub)), members)
        v = v[v["measure"].str.contains("buyers")]
        v["measure"] = v["measure"].str.replace("buyers", "visitors")
        c = attribution_gap(conv, t, spend, members)
        c["measure"] = c["measure"].str.replace("revenue-equivalent", "revenue ($)")
        parts.append(pd.concat([v, c]).assign(campaign=campaign, list=name))
    return pd.concat(parts)


def holdout(sub: pd.DataFrame, t: np.ndarray, setups: dict, campaign: str) -> pd.DataFrame:
    """D34: holdout precision on visit for the 64,000-customer file and the top-30% list."""
    y = sub["visit"].to_numpy(float)
    top = setups["A"].scenario.prob == 1
    out = []
    for name, members, n, shares in (
        ("whole file", np.ones(len(sub), bool), 64_000, HOLDOUT_SHARES),
        ("A: top 30%", top, 19_201, TOP_LIST_SHARES),
    ):
        p1, p0 = y[t & members].mean(), y[~t & members].mean()
        out.append(
            holdout_precision(p1, p0, n, shares, p1 - p0).assign(campaign=campaign, list=name)
        )
    return pd.concat(out)


def main(n_draws: int = N_DRAWS, n_jobs: int | None = None) -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    n_jobs = n_jobs or max(1, (os.cpu_count() or 2) - 2)
    df = h.load_customers()
    readout(df).to_csv(RESULTS / "hillstrom_readout.csv", index=False)

    out: dict[str, list[pd.DataFrame]] = {}
    for campaign in h.CAMPAIGNS:
        print(f"campaign: {campaign}", flush=True)
        sub, setups = h.build_setups(df, campaign)
        t = h.treatment(sub, campaign)
        y = sub[h.PRIMARY_OUTCOME].to_numpy(float)
        res = run_study(
            y,
            t,
            setups,
            n_draws,
            campaign_seed(campaign),
            h.BANDWIDTHS,
            h.RD_TRUTH_HALF_WIDTH,
            n_jobs,
        )
        frames = {
            "truth": res.truth,
            "draws": res.draws,
            "draw_truths": res.draw_truths,
            "hidden_paired": res.hidden_paired,
            "attribution": attribution(sub, t, setups, campaign),
            "holdout": holdout(sub, t, setups, campaign),
        }
        for key, frame in frames.items():
            out.setdefault(key, []).append(frame.assign(campaign=campaign))

    for key, frames in out.items():
        pd.concat(frames).to_csv(RESULTS / f"hillstrom_{key}.csv", index=False)
    print(f"saved results to {RESULTS}")
    return 0
