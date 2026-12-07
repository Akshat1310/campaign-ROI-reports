"""Static charts for the docs: one shared style, titles that state the finding."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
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
