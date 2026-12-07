"""Static charts for the docs: one shared style, titles that state the finding."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from uplift.experiment import Estimate  # noqa: E402

SERIES = "#257de0"
TEXT = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"
REFERENCE = "#9c9c9c"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "text.color": TEXT,
        "axes.labelcolor": TEXT_SECONDARY,
        "axes.edgecolor": GRID,
        "xtick.color": TEXT_SECONDARY,
        "ytick.color": TEXT,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.grid.axis": "x",
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "savefig.dpi": 200,
        "savefig.bbox": "tight",
        "figure.facecolor": "white",
    }
)


def _title(ax: plt.Axes, title: str, subtitle: str | None) -> None:
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold", color=TEXT, pad=22)
    if subtitle:
        ax.text(0, 1.02, subtitle, transform=ax.transAxes, color=TEXT_SECONDARY, fontsize=9)


def balance_plot(
    smd: pd.DataFrame,
    path: Path,
    title: str,
    subtitle: str | None = None,
    threshold: float = 0.1,
) -> Path:
    """Dot plot of standardized mean differences with the +/- threshold marked."""
    data = smd.assign(abs_smd=smd["smd"].abs()).sort_values("abs_smd")
    fig, ax = plt.subplots(figsize=(7.5, 0.24 * len(data) + 1.4))
    ax.axvline(0, color=REFERENCE, linewidth=1)
    for x in (-threshold, threshold):
        ax.axvline(x, color=REFERENCE, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(threshold, len(data) - 0.3, f" |SMD| = {threshold}", color=TEXT_SECONDARY, fontsize=8)
    ax.scatter(data["smd"], range(len(data)), s=36, color=SERIES, zorder=3, edgecolor="white")
    ax.set_yticks(range(len(data)), data["covariate"], fontsize=8)
    ax.set_xlim(-threshold * 1.6, threshold * 1.6)
    ax.set_xlabel("Standardized mean difference (SMS arm minus control)")
    ax.tick_params(axis="y", length=0)
    _title(ax, title, subtitle)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path


def estimates_plot(
    estimates: Sequence[Estimate],
    path: Path,
    title: str,
    subtitle: str | None = None,
    scale: float = 100.0,
    unit: str = "percentage points",
) -> Path:
    """Point estimates with 95% intervals, one row per method, first method on top."""
    fig, ax = plt.subplots(figsize=(7.5, 0.55 * len(estimates) + 1.4))
    rows = list(reversed(estimates))
    for i, e in enumerate(rows):
        ax.plot([e.ci_low * scale, e.ci_high * scale], [i, i], color=SERIES, linewidth=2, zorder=2)
        ax.scatter(e.estimate * scale, i, s=50, color=SERIES, zorder=3, edgecolor="white")
        ax.text(
            e.ci_high * scale,
            i,
            f"  {e.estimate * scale:+.2f} [{e.ci_low * scale:.2f}, {e.ci_high * scale:.2f}]",
            va="center",
            color=TEXT_SECONDARY,
            fontsize=8,
        )
    ax.axvline(0, color=REFERENCE, linewidth=1)
    ax.set_yticks(range(len(rows)), [e.method for e in rows])
    ax.tick_params(axis="y", length=0)
    lo = min(0.0, min(e.ci_low for e in rows) * scale)
    hi = max(e.ci_high for e in rows) * scale
    ax.set_xlim(lo - 0.1 * hi, hi * 1.45)
    ax.set_xlabel(f"Effect of the SMS on purchase rate ({unit}), 95% interval")
    _title(ax, title, subtitle)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path


def _save(fig: plt.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path


def benchmark_error_plot(
    scored: pd.DataFrame,
    draws: pd.DataFrame,
    path: Path,
    title: str,
    subtitle: str | None = None,
    scenarios: Sequence[str] | None = None,
    methods: Sequence[str] | None = None,
    tolerance: float = 0.5,
    xlim: tuple[float, float] = (-4.0, 6.0),
) -> Path:
    """One panel per scenario, one row per method: mean error (estimate minus truth, pp) with
    the 2.5-97.5 percentile range of the draws, the +/- tolerance band shaded. Errors beyond
    the axis are drawn at the edge with their value written next to them, so one huge error
    does not flatten the rest."""
    scenarios = list(scenarios or scored["scenario"].unique())
    methods = list(methods or scored["method"].unique())
    d = draws.merge(scored[["scenario", "method", "truth"]], on=["scenario", "method"])
    d["error_pp"] = 100 * (d["estimate"] - d["truth"])
    lo_lim, hi_lim = xlim
    fig, axes = plt.subplots(
        len(scenarios),
        1,
        figsize=(7.5, (0.27 * len(methods) + 0.55) * len(scenarios) + 0.9),
        sharex=True,
    )
    axes = np.atleast_1d(axes)
    for ax, sc in zip(axes, scenarios, strict=True):
        ms = [m for m in methods if ((d["scenario"] == sc) & (d["method"] == m)).any()]
        ax.axvspan(-tolerance, tolerance, color=GRID, zorder=0)
        ax.axvline(0, color=REFERENCE, linewidth=1, zorder=1)
        for i, m in enumerate(reversed(ms)):
            e = d.loc[(d["scenario"] == sc) & (d["method"] == m), "error_pp"]
            mean, (p_lo, p_hi) = e.mean(), np.percentile(e, [2.5, 97.5])
            seg = np.clip([p_lo, p_hi], lo_lim, hi_lim)
            ax.plot(seg, [i, i], color=SERIES, linewidth=2, zorder=2, solid_capstyle="round")
            shown = float(np.clip(mean, lo_lim, hi_lim))
            ax.scatter(shown, i, s=40, color=SERIES, zorder=3, edgecolor="white")
            if mean != shown:
                ax.annotate(
                    f"{mean:+.1f} pp",
                    (shown, i),
                    xytext=(-6 if mean > 0 else 6, 0),
                    textcoords="offset points",
                    ha="right" if mean > 0 else "left",
                    va="center",
                    fontsize=8,
                    color=TEXT,
                    fontweight="bold",
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5},
                    zorder=4,
                )
        ax.set_yticks(range(len(ms)), list(reversed(ms)), fontsize=8)
        ax.tick_params(axis="y", length=0)
        truth = scored.loc[scored["scenario"] == sc, "truth"].iloc[0]
        ax.set_title(
            f"{sc}  (true effect {100 * truth:+.2f} pp)",
            loc="left",
            fontsize=9,
            color=TEXT_SECONDARY,
        )
        ax.set_xlim(lo_lim, hi_lim)
    axes[-1].set_xlabel(
        f"Error of the estimate (pp): mean and 95% range of draws; shaded = ±{tolerance} pp"
    )
    h = fig.get_figheight()
    fig.text(
        0.01, 1 - 0.12 / h, title, ha="left", va="top", fontsize=12, fontweight="bold", color=TEXT
    )
    if subtitle:
        fig.text(
            0.01, 1 - 0.40 / h, subtitle, ha="left", va="top", color=TEXT_SECONDARY, fontsize=9
        )
    fig.tight_layout(rect=(0, 0, 1, 1 - 0.65 / h))
    return _save(fig, path)


def attribution_plot(
    gap: pd.DataFrame,
    path: Path,
    title: str,
    subtitle: str | None = None,
) -> Path:
    """Attributed vs incremental buyers per campaign, horizontal bars on one count axis,
    each bar labelled with its value (incremental with its 95% interval)."""
    camps = list(gap["campaign"].unique())
    fig, ax = plt.subplots(figsize=(7.5, 1.1 * len(camps) + 1.4))
    rows, labels = [], []
    for c in camps:
        g = gap[gap["campaign"] == c].set_index("measure")
        rows += [g.loc["incremental buyers"], g.loc["attributed buyers"]]
        labels += [f"{c}: incremental", f"{c}: credited by report"]
    for i, (r, lab) in enumerate(zip(rows, labels, strict=True)):
        incremental = lab.endswith("incremental")
        ax.barh(i, r["value"], height=0.6, color=SERIES if incremental else REFERENCE)
        text = (
            f"  {r['value']:,.0f}  [{r['ci_low']:,.0f}, {r['ci_high']:,.0f}]"
            if incremental
            else f"  {r['value']:,.0f}"
        )
        ax.text(r["value"], i, text, va="center", fontsize=8, color=TEXT)
    ax.set_yticks(range(len(rows)), labels, fontsize=8)
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, max(r["value"] for r in rows) * 1.25)
    ax.xaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
    ax.set_xlabel("Buyers after the SMS (incremental with 95% interval)")
    _title(ax, title, subtitle)
    return _save(fig, path)


def holdout_plot(
    precision: pd.DataFrame,
    path: Path,
    title: str,
    subtitle: str | None = None,
) -> Path:
    """Two panels on a shared holdout-share axis (no dual y-axis): CI half-width of the
    effect, and incremental buyers forgone."""
    x = 100 * precision["holdout_share"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.6), sharex=True)
    for ax, col, scale, ylabel in (
        (a1, "ci_half_width", 100, "95% CI half-width (pp)"),
        (a2, "forgone_incremental_buyers", 1, "Incremental buyers forgone"),
    ):
        y = precision[col] * scale
        ax.plot(x, y, color=SERIES, linewidth=2, marker="o", markersize=5, markeredgecolor="white")
        for xi, yi in zip(x, y, strict=True):
            ax.annotate(
                f"{yi:,.2f}" if scale == 100 else f"{yi:,.0f}",
                (xi, yi),
                xytext=(0, 7),
                textcoords="offset points",
                ha="center",
                fontsize=7,
                color=TEXT_SECONDARY,
            )
        ax.set_ylabel(ylabel)
        ax.set_xlabel("Holdout share of the list (%)")
        ax.set_ylim(0, y.max() * 1.2)
        ax.grid(axis="y", color=GRID)
    fig.suptitle(title, x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT)
    if subtitle:
        fig.text(0.01, 0.9, subtitle, color=TEXT_SECONDARY, fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    return _save(fig, path)
