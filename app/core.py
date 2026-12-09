"""Data and calculations behind the decision app, kept free of Streamlit so tests can import them
(docs/decisions.md D46).

Profit comes from `uplift.profit`, the same code the Excel and Power BI reconciliation uses.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

APP_DIR = Path(__file__).resolve().parent
DATA = APP_DIR / "data"
sys.path.insert(0, str(APP_DIR.parent / "src"))

from uplift.profit import (  # noqa: E402
    break_even_uplift,
    curve_gain_vs_all,
    curve_profit,
    gain_from_curve,
    optimum,
)

BASE_RANKING = "causal_forest"
BASE_MARGIN_PER_MILLE = 246  # Power BI parameter: 100 to 400
BASE_COST_KOPECKS = 300  # Power BI parameter: 50 to 800, step 10
BASE_DEPTH_PCT = 70

ATTRIBUTION = "X5 Retail Group (RetailHero hackathon, 2019) and Kevin Hillstrom (MineThatData)"


@cache
def table(name: str) -> pd.DataFrame:
    return pd.read_parquet(DATA / f"{name}.parquet")


def constants() -> pd.Series:
    return table("model_constants").iloc[0]


def rankings() -> pd.DataFrame:
    return table("rankings").sort_values("sort_order", ignore_index=True)


def curve(score: str) -> pd.DataFrame:
    c = table("profit_curve")
    return c[c["score"] == score].sort_values("depth_pct", ignore_index=True)


@dataclass(frozen=True)
class Targeting:
    """Every figure on the targeting page for one set of inputs (roubles unless stated)."""

    curve: pd.DataFrame  # depth_pct, profit, profit_low, profit_high, gain_vs_all (+ interval)
    best_depth: float
    best_profit: float
    eval_depth: float
    eval_profit: float
    eval_low: float
    eval_high: float
    all_profit: float
    all_low: float
    all_high: float
    gain_vs_all: float
    gain_vs_all_low: float
    gain_vs_all_high: float
    break_even_cost_all: float  # SMS cost at which sending to everyone breaks even
    break_even_uplift: float  # effect on purchase probability one SMS needs to pay for itself


def targeting(score: str, margin: float, cost: float, depth_pct: int) -> Targeting:
    k = constants()
    n = float(k["list_size_estimated"])
    c = curve(score)
    point, low, high = curve_profit(c, margin, cost, n)
    gain, gain_low, gain_high = curve_gain_vs_all(c, margin, cost, n)
    g = gain_from_curve(c, n)
    best = optimum(g, margin, cost)
    i = int(np.flatnonzero(c["depth_pct"].to_numpy() == depth_pct)[0])
    last = len(c) - 1
    out = pd.DataFrame(
        {
            "depth_pct": c["depth_pct"],
            "profit": point,
            "profit_low": low,
            "profit_high": high,
            "gain_vs_all": gain,
            "gain_vs_all_low": gain_low,
            "gain_vs_all_high": gain_high,
        }
    )
    return Targeting(
        curve=out,
        best_depth=best.depth,
        best_profit=best.profit,
        eval_depth=depth_pct / 100,
        eval_profit=float(point[i]),
        eval_low=float(low[i]),
        eval_high=float(high[i]),
        all_profit=float(point[last]),
        all_low=float(low[last]),
        all_high=float(high[last]),
        gain_vs_all=float(gain[i]),
        gain_vs_all_low=float(gain_low[i]),
        gain_vs_all_high=float(gain_high[i]),
        break_even_cost_all=float(margin * g["incremental_revenue"].iloc[last] / n),
        break_even_uplift=break_even_uplift(float(k["mean_receipt_value"]), margin, cost),
    )


def base_case() -> Targeting:
    return targeting(
        BASE_RANKING, BASE_MARGIN_PER_MILLE / 1000, BASE_COST_KOPECKS / 100, BASE_DEPTH_PCT
    )


def rub(x: float) -> str:
    """Roubles with thousands grouped 226,010 and a real minus sign."""
    return f"{x:,.0f} ₽".replace("-", "−")  # no-break space keeps ₽ with its number


def pp(x: float, digits: int = 2) -> str:
    return f"{x:+.{digits}f} pp".replace("-", "−")
