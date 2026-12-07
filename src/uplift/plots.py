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
    tol = f"{tolerance:.2f}".rstrip("0").rstrip(".")
    axes[-1].set_xlabel(
        f"Error of the estimate (pp): mean and 95% range of draws; shaded = ±{tol} pp"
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


def _money(x: float, prefix: str) -> str:
    """Signed amount with the prefix after the sign: -$221, not $-221."""
    return f"{'−' if x < 0 else ''}{prefix}{abs(x):,.0f}"


def attribution_plot(
    gap: pd.DataFrame,
    path: Path,
    title: str,
    subtitle: str | None = None,
    quantity: str = "buyers",
    xlabel: str = "Buyers after the SMS (incremental with 95% interval)",
    prefix: str = "",
) -> Path:
    """Attributed vs incremental `quantity` (buyers, visitors, revenue ($), ...) per
    campaign, horizontal bars on one axis, each bar labelled with its value (incremental with
    its 95% interval). `prefix` goes before every number (e.g. "$")."""
    camps = list(gap["campaign"].unique())
    fig, ax = plt.subplots(figsize=(7.5, 1.1 * len(camps) + 1.4))
    rows, labels = [], []
    for c in camps:
        g = gap[gap["campaign"] == c].set_index("measure")
        rows += [g.loc[f"incremental {quantity}"], g.loc[f"attributed {quantity}"]]
        labels += [f"{c}: incremental", f"{c}: credited by report"]
    for i, (r, lab) in enumerate(zip(rows, labels, strict=True)):
        incremental = lab.endswith("incremental")
        ax.barh(i, r["value"], height=0.6, color=SERIES if incremental else REFERENCE)
        value, low, high = (_money(r[k], prefix) for k in ("value", "ci_low", "ci_high"))
        text = f"  {value}  [{low}, {high}]" if incremental else f"  {value}"
        ax.text(r["value"], i, text, va="center", fontsize=8, color=TEXT)
    ax.set_yticks(range(len(rows)), labels, fontsize=8)
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, max(r["value"] for r in rows) * 1.25)
    ax.xaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter(prefix + "{x:,.0f}"))
    ax.set_xlabel(xlabel)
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


# Fixed categorical order for the replication chart: X5, then each Hillstrom campaign.
# Marker shapes repeat the identity so it never rests on colour alone.
STUDY_STYLE = {
    "X5 SMS": ("#257de0", "o"),
    "Hillstrom Mens e-mail": ("#f47230", "s"),
    "Hillstrom Womens e-mail": ("#00b894", "^"),
}


def replication_plot(
    table: pd.DataFrame,
    path: Path,
    title: str,
    subtitle: str | None = None,
    scenarios: Sequence[str] | None = None,
    methods: Sequence[str] | None = None,
    tolerance_pct: float = 15.0,
    xlim: tuple[float, float] = (-60.0, 120.0),
) -> Path:
    """One panel per scenario, one row per method, one marker per study: mean bias as a
    percentage of that study's true effect, with its 95% interval (D27), the +/- tolerance
    band shaded. `table` needs columns study, scenario, method, rel_bias, rel_low, rel_high
    (all in %). Values beyond the axis are drawn at the edge with their value written."""
    scenarios = list(scenarios or table["scenario"].unique())
    methods = list(methods or table["method"].unique())
    studies = [s for s in STUDY_STYLE if s in set(table["study"])]
    lo_lim, hi_lim = xlim
    offsets = np.linspace(-0.27, 0.27, len(studies))
    fig, axes = plt.subplots(
        len(scenarios),
        1,
        figsize=(7.5, (0.5 * len(methods) + 0.55) * len(scenarios) + 1.1),
        sharex=True,
    )
    axes = np.atleast_1d(axes)
    for ax, sc in zip(axes, scenarios, strict=True):
        ax.axvspan(-tolerance_pct, tolerance_pct, color=GRID, zorder=0)
        ax.axvline(0, color=REFERENCE, linewidth=1, zorder=1)
        for i, m in enumerate(reversed(methods)):
            for off, st in zip(offsets, studies, strict=True):
                row = table[(table["study"] == st) & (table["scenario"] == sc)]
                row = row[row["method"] == m]
                if row.empty:
                    continue
                r = row.iloc[0]
                color, marker = STUDY_STYLE[st]
                y = i + off
                seg = np.clip([r["rel_low"], r["rel_high"]], lo_lim, hi_lim)
                ax.plot(seg, [y, y], color=color, linewidth=2, zorder=2, solid_capstyle="round")
                shown = float(np.clip(r["rel_bias"], lo_lim, hi_lim))
                ax.scatter(shown, y, s=42, color=color, marker=marker, zorder=3, edgecolor="white")
                if r["rel_bias"] != shown:
                    ax.annotate(
                        f"{r['rel_bias']:+,.0f}%",
                        (shown, y),
                        xytext=(-7 if r["rel_bias"] > 0 else 7, 0),
                        textcoords="offset points",
                        ha="right" if r["rel_bias"] > 0 else "left",
                        va="center",
                        fontsize=7,
                        color=TEXT,
                        bbox={"facecolor": "white", "edgecolor": "none", "pad": 1},
                        zorder=4,
                    )
        ax.set_yticks(range(len(methods)), list(reversed(methods)), fontsize=8)
        ax.tick_params(axis="y", length=0)
        ax.set_ylim(-0.6, len(methods) - 0.4)
        ax.set_title(sc, loc="left", fontsize=9, color=TEXT_SECONDARY)
        ax.set_xlim(lo_lim, hi_lim)
    axes[-1].set_xlabel(
        f"Bias as % of the true effect: mean and 95% interval; shaded = ±{tolerance_pct:g}%"
    )
    handles = [
        plt.Line2D([], [], color=STUDY_STYLE[s][0], marker=STUDY_STYLE[s][1], linewidth=2, label=s)
        for s in studies
    ]
    h = fig.get_figheight()
    fig.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(0.01, 1 - 0.62 / h),
        ncol=len(studies),
        frameon=False,
        fontsize=8,
    )
    fig.text(
        0.01, 1 - 0.12 / h, title, ha="left", va="top", fontsize=12, fontweight="bold", color=TEXT
    )
    if subtitle:
        fig.text(
            0.01, 1 - 0.40 / h, subtitle, ha="left", va="top", color=TEXT_SECONDARY, fontsize=9
        )
    fig.tight_layout(rect=(0, 0, 1, 1 - 0.95 / h))
    return _save(fig, path)


# Fixed order and identity for the Phase 5 targeting scores. Each score gets a distinct
# hue and marker, so identity never rests on colour alone.
SCORE_STYLE = {
    "t_learner": ("T-learner", "#257de0", "o"),
    "class_transformation": ("Class transformation", "#00b894", "s"),
    "causal_forest": ("Causal forest", "#8e5bd9", "D"),
    "purchase_probability": ("Purchase probability", "#f47230", "^"),
    "spend_90d": ("90-day spend", "#c2410c", "v"),
    "random": ("Random", REFERENCE, None),
}


def segment_plot(
    effects: pd.DataFrame,
    overall: float,
    path: Path,
    title: str,
    subtitle: str | None = None,
    family_labels: dict[str, str] | None = None,
) -> Path:
    """Segment effects with 95% CIs, grouped by family, with the overall effect marked."""
    family_labels = family_labels or {}
    rows, labels, heads = [], [], []
    for family, g in effects.groupby("family", sort=False):
        heads.append(len(rows))
        rows.append(None)
        labels.append(family_labels.get(family, family))
        for _, r in g.iterrows():
            rows.append(r)
            labels.append(f"   {r['level']}")
    n = len(rows)
    fig, ax = plt.subplots(figsize=(7.5, 0.22 * n + 1.4))
    ax.axvline(0, color=REFERENCE, linewidth=1)
    ax.axvline(100 * overall, color=SERIES, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(100 * overall, -1.2, f" overall {100 * overall:+.2f}", color=SERIES, fontsize=8)
    for i, r in enumerate(rows):
        if r is None:
            continue
        y = n - 1 - i
        ax.plot([100 * r["ci_low"], 100 * r["ci_high"]], [y, y], color=SERIES, linewidth=1.8)
        ax.scatter(100 * r["effect"], y, s=30, color=SERIES, zorder=3, edgecolor="white")
    ax.set_yticks([n - 1 - i for i in range(n)], labels, fontsize=8)
    for i in heads:
        ax.get_yticklabels()[i].set_fontweight("bold")
        ax.get_yticklabels()[i].set_color(TEXT)
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-1.6, n - 0.4)
    ax.set_xlabel("Effect of the SMS on purchase rate (pp), 95% interval")
    _title(ax, title, subtitle)
    return _save(fig, path)


def gain_plot(
    gain: pd.DataFrame,
    path: Path,
    title: str,
    subtitle: str | None = None,
    column: str = "incremental_buyers",
    ylabel: str = "Incremental buyers on a 200,039-client list",
    band: str | None = None,
    scores: Sequence[str] | None = None,
) -> Path:
    """One line per targeting score against depth; optional 95% band for one score
    (columns `{column}_low` / `{column}_high` or profit_low / profit_high)."""
    scores = scores or [s for s in SCORE_STYLE if s in set(gain["score"])]
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.axhline(0, color=REFERENCE, linewidth=1)
    for s in scores:
        label, color, marker = SCORE_STYLE[s]
        g = gain[gain["score"] == s]
        x, y = 100 * g["depth"], g[column]
        if s == band:
            ax.fill_between(x, g["profit_low"], g["profit_high"], color=color, alpha=0.15, lw=0)
        style = (0, (4, 3)) if s == "random" else "-"
        ax.plot(
            x,
            y,
            color=color,
            linewidth=1.8,
            linestyle=style,
            label=label,
            marker=marker,
            markevery=10,
            markersize=5,
            markeredgecolor="white",
        )
    ax.set_xlabel("Share of the list targeted, highest score first (%)")
    ax.set_ylabel(ylabel)
    ax.yaxis.set_major_formatter(
        matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1000:+,.0f}k" if v else "0")
        if gain[column].abs().max() >= 10_000
        else matplotlib.ticker.StrMethodFormatter("{x:,.0f}")
    )
    ax.grid(axis="y", color=GRID)
    ax.legend(frameon=False, fontsize=8, loc="best")
    _title(ax, title, subtitle)
    return _save(fig, path)


def decile_plot(
    deciles: pd.DataFrame,
    overall: float,
    break_even: float | None,
    path: Path,
    title: str,
    subtitle: str | None = None,
) -> Path:
    """Observed effect by score decile with 95% CIs; overall effect and break-even marked."""
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    ax.set_axisbelow(True)
    x = deciles["decile"]
    ax.bar(x, 100 * deciles["effect"], color=SERIES, width=0.65)
    ax.errorbar(
        x,
        100 * deciles["effect"],
        yerr=[
            100 * (deciles["effect"] - deciles["ci_low"]),
            100 * (deciles["ci_high"] - deciles["effect"]),
        ],
        fmt="none",
        ecolor=TEXT,
        elinewidth=1,
        capsize=3,
    )
    ax.axhline(0, color=REFERENCE, linewidth=1)
    ax.axhline(100 * overall, color=TEXT_SECONDARY, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(
        10.75,
        100 * overall,
        f"overall {100 * overall:+.2f}",
        va="center",
        fontsize=8,
        color=TEXT_SECONDARY,
        clip_on=False,
    )
    if break_even is not None:
        ax.axhline(100 * break_even, color="#c2410c", linewidth=1, linestyle=(0, (1, 2)))
        ax.text(
            10.75,
            100 * break_even,
            f"break-even {100 * break_even:.2f}",
            va="center",
            fontsize=8,
            color="#c2410c",
            clip_on=False,
        )
    ax.set_xlim(0.4, 10.6)
    ax.set_xticks(x, [str(d) for d in x])
    ax.set_xlabel("Decile of predicted uplift (1 = highest), test split")
    ax.set_ylabel("Effect on purchase rate (pp)")
    ax.grid(axis="x", visible=False)
    ax.grid(axis="y", color=GRID)
    _title(ax, title, subtitle)
    return _save(fig, path)


def sensitivity_plot(
    grid: pd.DataFrame,
    path: Path,
    title: str,
    subtitle: str | None = None,
) -> Path:
    """Optimal targeting depth for each margin x SMS cost, annotated with the profit."""
    depth = grid.pivot_table(index="margin", columns="sms_cost", values="optimal_depth")
    prof = grid.pivot_table(index="margin", columns="sms_cost", values="max_profit")
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    im = ax.imshow(100 * depth.to_numpy(), cmap="Blues", vmin=0, vmax=100, aspect="auto")
    for i in range(depth.shape[0]):
        for j in range(depth.shape[1]):
            d = 100 * depth.iat[i, j]
            ax.text(
                j,
                i,
                f"{d:.0f}%\n{prof.iat[i, j] / 1000:,.0f}k ₽",
                ha="center",
                va="center",
                fontsize=7,
                color="white" if d > 55 else TEXT,
            )
    ax.set_xticks(range(depth.shape[1]), [f"{c:g} ₽" for c in depth.columns])
    ax.set_yticks(range(depth.shape[0]), [f"{100 * m:.1f}%" for m in depth.index])
    ax.set_xlabel("SMS cost per message")
    ax.set_ylabel("Gross margin")
    ax.grid(False)
    fig.colorbar(im, ax=ax, label="Optimal depth (% of list)", shrink=0.85)
    _title(ax, title, subtitle)
    return _save(fig, path)
